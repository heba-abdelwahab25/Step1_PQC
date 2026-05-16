import os
import sys
from pathlib import Path
import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry
from flask import Flask, request, Response, jsonify

# Ensure the project root is in the path so we can import 'core'
project_root = str(Path(__file__).resolve().parent.parent)
if project_root not in sys.path:
    sys.path.append(project_root)

from core.logging.logger import setup_logger

app = Flask(__name__)
logger = setup_logger("Gateway")

@app.route("/health")
def health():
    return {"status": "ok"}


# Service registry mapping path prefixes to backend service URLs
# Configure retry strategy
retry_strategy = Retry(
    total=3,
    backoff_factor=0.5,
    status_forcelist=[502, 503, 504],
    allowed_methods=["HEAD", "GET", "OPTIONS", "POST", "PUT", "DELETE", "PATCH"]
)
adapter = HTTPAdapter(max_retries=retry_strategy)
http_session = requests.Session()
http_session.mount("http://", adapter)
http_session.mount("https://", adapter)

SERVICES = {
    "banking": "http://127.0.0.1:5001",
    "healthcare": "http://127.0.0.1:5002",
    "messaging": "http://127.0.0.1:5003",
    "filevault": "http://127.0.0.1:5004",
    "iot": "http://127.0.0.1:5005",
}

PORT = int(os.environ.get("GATEWAY_PORT", 8000))

@app.route('/', methods=['GET'])
def index():
    logger.info("Gateway index accessed")
    return jsonify({
        "name": "Central Gateway",
        "status": "online",
        "services": list(SERVICES.keys())
    })

# --- FUTURE INTEGRATION POINTS ---
# TODO: Future PQC Controller Integration
# This layer will handle post-quantum cryptographic handshakes, key encapsulation,
# and signature verification before allowing requests to reach the services.

# TODO: Future Proxy Layer
# This layer will handle traffic monitoring, CBOM telemetry, and advanced routing
# logic before forwarding requests.
# ---------------------------------

@app.route('/<service_name>', defaults={'path': ''}, methods=['GET', 'POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS', 'HEAD'])
@app.route('/<service_name>/', defaults={'path': ''}, methods=['GET', 'POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS', 'HEAD'])
@app.route('/<service_name>/<path:path>', methods=['GET', 'POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS', 'HEAD'])
def proxy(service_name, path):
    if service_name not in SERVICES:
        logger.warning(f"Service '{service_name}' not found")
        return jsonify({"error": f"Service '{service_name}' not found"}), 404

    backend_url = f"{SERVICES[service_name]}/{path}"
    
    logger.info(f"[Gateway] {request.method} /{service_name}/{path} -> forwarding to {service_name}_service:{SERVICES[service_name].split(':')[-1]}")

    # Extract original headers and payload
    # Extract original headers (excluding Host and Content-Length)
    headers = {key: value for (key, value) in request.headers if key.lower() not in ['host', 'content-length']}
    
    # Optional: Implement future proxy logic here (e.g. inject tracing IDs, PQC keys)
    headers["X-Forwarded-For"] = request.remote_addr
    headers["X-Gateway"] = "Central-Gateway"

    try:
        # Forward the request to the target service
        resp = http_session.request(
            method=request.method,
            url=backend_url,
            headers=headers,
            data=request.get_data(),
            cookies=request.cookies,
            allow_redirects=False,
            timeout=5
        )

        # Build response to send back to client
        excluded_headers = ['content-encoding', 'content-length', 'transfer-encoding', 'connection']
        resp_headers = []
        for name, value in resp.raw.headers.items():
            if name.lower() not in excluded_headers:
                if name.lower() == 'location':
                    # Rewrite redirect Location to include the service prefix
                    if value.startswith('/'):
                        value = f"/{service_name}{value}"
                    elif value.startswith(SERVICES[service_name]):
                        value = value.replace(SERVICES[service_name], f"{request.host_url}{service_name}")
                elif name.lower() == 'set-cookie':
                    # Rewrite cookie path to be service-specific
                    if 'Path=/' in value:
                        value = value.replace('Path=/', f'Path=/{service_name}/')
                resp_headers.append((name, value))

        # ---- NEW: HTML Body Rewriting (Experimental) ----
        # If it's HTML, we should try to fix absolute links (e.g. href="/")
        content = resp.content
        if "text/html" in resp.headers.get("Content-Type", ""):
            # Replace absolute links like href="/" or href="/auth" with /{service_name}/...
            # This is a bit brute-force but works for simple Flask apps
            content = content.replace(b'href="/', f'href="/{service_name}/'.encode())
            content = content.replace(b'action="/', f'action="/{service_name}/'.encode())
            # Fix double slashes if any resulted
            content = content.replace(f'/{service_name}//'.encode(), f'/{service_name}/'.encode())

        logger.info(f"[gateway] response received from {service_name}")
        return Response(content, resp.status_code, resp_headers)

    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
        logger.error(f"Service '{service_name}' is unavailable: {e}")
        return jsonify({
            "error": "service_unavailable",
            "service": service_name,
            "details": str(e)
        }), 503
    except requests.exceptions.RequestException as e:
        logger.error(f"Proxy error forwarding to {service_name}: {e}")
        return jsonify({
            "error": "gateway_proxy_error",
            "details": str(e)
        }), 502

if __name__ == '__main__':
    # Disable debug mode for better stability when managed by launcher
    app.run(host='0.0.0.0', port=PORT, debug=False)
