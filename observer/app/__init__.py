import os
import time
import uuid
import threading
from datetime import timedelta

from flask import Flask, request, redirect, g
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from flask_login import LoginManager
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import generate_password_hash
from sqlalchemy import text, event
from sqlalchemy.engine import Engine
from sqlalchemy.pool import NullPool
from sqlalchemy.exc import OperationalError

db = SQLAlchemy()
login_manager = LoginManager()

import sqlite3
import queue

# Global queue for asynchronous CBOM ingestion
ingestion_queue = queue.Queue(maxsize=10000)

# Global lock to serialize SQLite writes and prevent "database is locked" errors
db_write_lock = threading.Lock()

def safe_db_execute(action_fn, retries=5):
    for attempt in range(retries):
        try:
            # 🔒 CRITICAL: enforce single writer
            with db_write_lock:
                result = action_fn()
                db.session.commit()
                return result

        except (sqlite3.OperationalError, OperationalError) as e:
            db.session.rollback()

            # handle SQLite lock
            if "database is locked" in str(e).lower() or "locked" in str(e).lower():
                time.sleep(0.2 * (attempt + 1))  # exponential backoff
                continue

            raise

    raise Exception("SQLite database locked after multiple retries")


def _send_cbom_event(payload: dict) -> None:
    """Send CBOM event to observer (self) for internal tracking"""
    try:
        import sqlite3
        import json
        import os
        import time
        from datetime import datetime

        # Debug: write to log file
        with open('cbom_debug.log', 'a') as f:
            f.write(f"CBOM event: {payload.get('source_component')} -> {payload.get('destination_component')} ({payload.get('api_endpoint')})\n")

        # Data normalization (done outside the lock to minimize lock duration)
        event = payload if isinstance(payload, dict) else {}
        event_conn = payload.get("connection") if isinstance(payload.get("connection"), dict) else {}
        crypto = payload.get("crypto") or event.get("crypto") or event_conn.get("crypto") or {}
        crypto = crypto if isinstance(crypto, dict) else {}
        
        ts_raw = payload.get("timestamp")
        ts_norm = None
        if isinstance(ts_raw, str) and ts_raw.strip():
            try:
                raw = ts_raw.strip()
                if raw.endswith("Z"):
                    raw = raw[:-1] + "+00:00"
                ts_dt = datetime.fromisoformat(raw)
                ts_norm = ts_dt.replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S.%f")
            except Exception:
                ts_norm = ts_raw.strip()

        # Serialize DB operations using global lock
        with db_write_lock:
            instance_path = os.path.join(os.path.dirname(__file__), '..', 'instance')
            db_path = os.path.join(instance_path, "observer.db")
            
            db_conn = sqlite3.connect(db_path, timeout=30, isolation_level=None)
            try:
                db_conn.execute("PRAGMA journal_mode=WAL")
                db_conn.execute("PRAGMA synchronous=NORMAL")
                db_conn.execute("PRAGMA busy_timeout=10000")
                
                c = db_conn.cursor()

                # Retry mechanism inside the lock
                max_retries = 3
                for attempt in range(max_retries):
                    try:
                        c.execute('''
                            INSERT INTO cbom_event (
                                event_id, timestamp, source_component, destination_component,
                                communication_protocol, message_type, status, payload_summary,
                                crypto_algorithm, api_endpoint, latency_ms
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ''', (
                            payload.get("event_id", str(uuid.uuid4())),
                            ts_norm,
                            payload.get("source_component"),
                            payload.get("destination_component", "observer"),
                            payload.get("communication_protocol", "HTTP"),
                            payload.get("message_type", "api_request"),
                            payload.get("status", "success"),
                            json.dumps(payload.get("payload_summary", {})),
                            (crypto.get("crypto_algorithm") if isinstance(crypto, dict) else None),
                            payload.get("api_endpoint"),
                            payload.get("latency_ms"),
                        ))
                        db_conn.commit()
                        break
                    except sqlite3.OperationalError as e:
                        if "locked" in str(e).lower() and attempt < max_retries - 1:
                            time.sleep(0.05)
                            continue
                        else:
                            raise e
            finally:
                db_conn.close()
    except Exception as e:
        print(f"CBOM logging failed: {e}")
        pass



def start_ingestion_worker(app):
    """Starts a background thread to process the ingestion queue."""
    def worker():
        from .models import CBOMEvent
        app.logger.info("Starting Async Ingestion Worker Thread")
        while True:
            try:
                batch = []
                try:
                    # Wait for at least one item
                    item = ingestion_queue.get(timeout=1.0)
                    batch.append(item)
                    
                    # Try to get more items to batch (up to 50)
                    while len(batch) < 50:
                        try:
                            batch.append(ingestion_queue.get_nowait())
                        except queue.Empty:
                            break
                except queue.Empty:
                    continue

                if not batch:
                    continue

                with app.app_context():
                    def _do_batch_insert():
                        for data in batch:
                            # Ensure data is a dict of CBOMEvent fields
                            if not isinstance(data, dict):
                                continue
                            event = CBOMEvent(**data)
                            db.session.merge(event)
                    
                    try:
                        # safe_db_execute handles the lock, retry, and commit
                        safe_db_execute(_do_batch_insert)
                    except Exception as e:
                        app.logger.error(f"Async Ingestion Worker Batch Error: {e}", exc_info=True)
                    finally:
                        for _ in range(len(batch)):
                            ingestion_queue.task_done()
            except Exception as outer_e:
                app.logger.critical(f"Async Ingestion Worker CRITICAL ERROR: {outer_e}", exc_info=True)
                time.sleep(2)  # Cool down before restart loop iteration

    t = threading.Thread(target=worker, daemon=True)
    t.start()


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)

    use_ssl = os.environ.get("OBSERVER_USE_SSL", "0").strip().lower() in {"1", "true", "yes", "on"}
    proxy_tls = os.environ.get("OBSERVER_PROXY_TLS", "0").strip().lower() in {"1", "true", "yes", "on"}
    effective_tls = bool(use_ssl or proxy_tls)
    enforce_https = os.environ.get("OBSERVER_ENFORCE_HTTPS", "").strip().lower() in {"1", "true", "yes", "on"}
    if os.environ.get("OBSERVER_ENFORCE_HTTPS") is None or os.environ.get("OBSERVER_ENFORCE_HTTPS", "").strip() == "":
        enforce_https = effective_tls

    # Trust reverse proxy headers (X-Forwarded-Proto/Host) so request.is_secure reflects TLS termination at the proxy.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    app.config.from_mapping(
        SECRET_KEY=os.environ.get("OBSERVER_SECRET_KEY", "observer-dev"),
        SQLALCHEMY_DATABASE_URI=os.environ.get(
            "OBSERVER_DATABASE_URI",
            "sqlite:///" + os.path.join(app.instance_path, "observer.db"),
        ),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        MAX_CONTENT_LENGTH=int(os.environ.get("OBSERVER_MAX_CONTENT_LENGTH", str(10 * 1024 * 1024))),  # 10MB
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=effective_tls,
        REMEMBER_COOKIE_SECURE=effective_tls,
        REMEMBER_COOKIE_HTTPONLY=True,
        REMEMBER_COOKIE_SAMESITE="Lax",
        SESSION_REFRESH_EACH_REQUEST=True,
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=int(os.environ.get("OBSERVER_SESSION_LIFETIME_MIN", "60"))),
        SQLALCHEMY_ENGINE_OPTIONS={
            "connect_args": {"timeout": 30, "check_same_thread": False},
            "poolclass": NullPool,
        },
    )

    if test_config:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)

    # SQLite Concurrency Fix: Global WAL mode and extended timeouts
    @event.listens_for(Engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA busy_timeout=10000")
            cursor.close()
        except Exception:
            pass

    db.init_app(app)

    # CORS: default to same-origin unless explicitly configured.
    cors_origins = os.environ.get("OBSERVER_CORS_ORIGINS", "").strip()
    if cors_origins:
        origins = [o.strip() for o in cors_origins.split(",") if o.strip()]
    else:
        if effective_tls:
            origins = ["https://127.0.0.1:5600", "https://localhost:5600"]
        else:
            origins = ["http://127.0.0.1:5600", "http://localhost:5600"]
    CORS(app, resources={r"/api/*": {"origins": origins}}, supports_credentials=True)

    login_manager.init_app(app)
    login_manager.login_view = "observer.login"

    @app.before_request
    def _cbom_before_request():
        g._cbom_req_started = time.monotonic()

    @app.after_request
    def _cbom_after_request(resp):
        try:
            # Debug: always write something
            with open('cbom_debug.log', 'a') as f:
                f.write(f"After request: {request.path}\n")

            started = getattr(g, "_cbom_req_started", None)
            latency_ms = round((time.monotonic() - started) * 1000.0, 3) if started is not None else None

            path = (request.path or "").strip()
            if not path or path.startswith("/static/") or not path.startswith("/api/"):
                return resp

            via_proxy = bool(getattr(request, "headers", {}).get("X-Forwarded-Proto"))
            src_comp = "proxy" if via_proxy else "frontend"
            proto = "HTTPS" if (request.is_secure if request else False) else "HTTP"

            payload = {
                "event_id": str(uuid.uuid4()),
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + f".{int((time.time() % 1) * 1000):03d}Z",
                "source_component": src_comp,
                "destination_component": "observer",
                "communication_protocol": proto,
                "message_type": "api_response",
                "status": "failure" if int(getattr(resp, "status_code", 200) or 0) >= 400 else "success",
                "api_endpoint": path[:255],
                "latency_ms": latency_ms,
                "payload_summary": {
                    "method": request.method,
                    "status_code": int(getattr(resp, "status_code", 200) or 0),
                    "path": path[:255],
                },
                "crypto": {},
            }
            # _send_cbom_event(payload)  # TEMP: disabled for SQLite lock isolation test
        except Exception:
            pass
        return resp

    @app.before_request
    def _enforce_https_redirect():
        if not enforce_https:
            return None
        # ProxyFix sets request.is_secure based on X-Forwarded-Proto.
        if request.is_secure:
            return None
        # Only redirect safe methods.
        if request.method not in {"GET", "HEAD"}:
            return None
        host = request.host
        return redirect(f"https://{host}{request.full_path}".rstrip("?"), code=301)

    @app.after_request
    def _security_headers(resp):
        # Basic hardening headers (NIST 800-52/800-53 SC, ISO 27002 A.10/A.12).
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")

        # CSP kept minimal to avoid breaking inline scripts/styles in this project.
        # Tighten later by migrating inline styles to CSS if desired.
        resp.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self';",
        )

        # HSTS only when HTTPS is actually used (either app TLS or proxy TLS).
        if effective_tls or (request.is_secure if request else False):
            resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return resp

    from .models import User

    @login_manager.user_loader
    def load_user(user_id: str):
        try:
            return User.query.get(int(user_id))
        except Exception:
            return None

    from .main import bp as main_bp
    app.register_blueprint(main_bp)

    with app.app_context():
        db.create_all()
        db.session.execute(text("PRAGMA journal_mode=WAL;"))
        db.session.execute(text("PRAGMA synchronous=NORMAL;"))
        db.session.commit()

        try:
            stmts = [
                "CREATE INDEX IF NOT EXISTS idx_cbom_ts ON cbom_event(timestamp)",
                "CREATE INDEX IF NOT EXISTS idx_cbom_src_dst_ts ON cbom_event(source_component, destination_component, timestamp)",
                "CREATE INDEX IF NOT EXISTS idx_cbom_proto_type_status_ts ON cbom_event(communication_protocol, message_type, status, timestamp)",
                "CREATE INDEX IF NOT EXISTS idx_cbom_api_ts ON cbom_event(api_endpoint, timestamp)",
            ]
            with db.engine.begin() as conn:
                for s in stmts:
                    try:
                        conn.execute(text(s))
                    except Exception:
                        pass
        except Exception:
            pass

        # Bootstrap a default admin if no users exist.
        if User.query.count() == 0:
            username = os.environ.get("OBSERVER_ADMIN_USERNAME", "admin")
            password = os.environ.get("OBSERVER_ADMIN_PASSWORD", "admin")
            role = os.environ.get("OBSERVER_ADMIN_ROLE", "admin")
            user = User(
                username=username,
                password_hash=generate_password_hash(password),
                role=role,
            )
            safe_db_execute(lambda: db.session.add(user))

        # Start the background ingestion worker
        start_ingestion_worker(app)

    return app

