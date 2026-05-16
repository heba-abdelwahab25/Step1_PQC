"""
start_all_services.py
==================
Starts the Central Gateway and all five sample applications in separate threads/processes.
Each app is self-contained and communicates with the Observer via CBOM telemetry.

Usage:
    python start_all_services.py [--apps gateway,banking,healthcare,messaging,filevault,iot]
    python start_all_services.py --list
    python start_all_services.py --apps gateway,banking        # start only gateway and banking
"""
from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import requests
import time
import threading
from pathlib import Path

# ─── App registry ──────────────────────────────────────────────────────────
SAMPLE_APPS: dict[str, dict] = {
    "gateway": {
        "module": "gateway/app.py",
        "port_env": "GATEWAY_PORT",
        "port": 8000,
        "crypto_alg": "N/A",
        "description": "Central API Gateway",
    },
    "banking": {
        "module": "services/banking_service/run.py",
        "port_env": "BANKING_PORT",
        "port": 5001,
        "crypto_alg": "Kyber-ML_KEM_768+AES-256-GCM",
        "description": "Secure Banking — account management and fund transfers",
    },
    "healthcare": {
        "module": "services/healthcare_service/run.py",
        "port_env": "HEALTHCARE_PORT",
        "port": 5002,
        "crypto_alg": "Kyber-ML_KEM_1024+AES-256-GCM",
        "description": "Health Portal — encrypted patient records (HIPAA-style)",
    },
    "messaging": {
        "module": "services/messaging_service/run.py",
        "port_env": "MESSAGING_PORT",
        "port": 5003,
        "crypto_alg": "Kyber-ML_KEM_512+AES-256-GCM+ML-DSA-65",
        "description": "Secure Messaging — end-to-end encrypted chat with Dilithium signatures",
    },
    "filevault": {
        "module": "services/file_vault_service/run.py",
        "port_env": "FILEVAULT_PORT",
        "port": 5004,
        "crypto_alg": "Kyber-ML_KEM_768+AES-256-GCM",
        "description": "File Vault — encrypted file storage with SHA-3-256 integrity",
    },
    "iot": {
        "module": "services/iot_gateway_service/run.py",
        "port_env": "IOT_PORT",
        "port": 5005,
        "crypto_alg": "Kyber-ML_KEM_512+ChaCha20-Poly1305",
        "description": "IoT Gateway — lightweight PQC for device management",
    },
}

BASE_DIR = Path(__file__).resolve().parent


def wait_for_readiness(name: str, port: int, timeout: int = 15) -> bool:
    start_time = time.time()
    url = f"http://127.0.0.1:{port}/health"
    while time.time() - start_time < timeout:
        try:
            resp = requests.get(url, timeout=1)
            if resp.status_code == 200:
                try:
                    data = resp.json()
                    if data.get("status") == "ok":
                        # Explicit print as requested for debugging
                        service_label = f"{name.capitalize()} service" if name != "gateway" else "Gateway"
                        print(f"{service_label} listening on 127.0.0.1:{port} ✔")
                        return True
                except:
                    # Gateway might return plain text status
                    if "ok" in resp.text.lower():
                        print(f"Gateway listening on 127.0.0.1:{port} ✔")
                        return True
        except requests.RequestException:
            pass
        time.sleep(0.5)
    return False


def _log_streamer(name: str, proc: subprocess.Popen):
    """Reads stdout from a process and prints it with a prefix."""
    for line in iter(proc.stdout.readline, ""):
        if not line:
            break
        print(f"[{name}] {line.strip()}")
    proc.stdout.close()


def _start_app(name: str, cfg: dict) -> subprocess.Popen:
    script = BASE_DIR / cfg["module"]
    env = {**os.environ, cfg["port_env"]: str(cfg["port"]), "REQUIRE_GATEWAY": "1"}
    proc = subprocess.Popen(
        [sys.executable, str(script)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1
    )
    # Start a background thread to stream logs to the console
    threading.Thread(target=_log_streamer, args=(name, proc), daemon=True).start()
    
    print(f"  ↳ [{name}] PID={proc.pid}  port={cfg['port']}  crypto={cfg.get('crypto_alg', 'N/A')}")
    return proc


def _kill_ports(ports: list[int]):
    """Kill any existing processes on the given ports (best-effort)."""
    import socket, subprocess
    for port in ports:
        try:
            result = subprocess.run(
                ["lsof", "-ti", f":{port}"], capture_output=True, text=True)
            for pid in result.stdout.strip().split():
                try:
                    os.kill(int(pid), signal.SIGTERM)
                except Exception:
                    pass
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(description="Run PQC sample apps and gateway")
    parser.add_argument("--apps", default=",".join(SAMPLE_APPS.keys()),
                        help="Comma-separated list of apps to start")
    parser.add_argument("--list", action="store_true", help="List available apps and exit")
    args = parser.parse_args()

    if args.list:
        print("\nAvailable sample apps:")
        for name, cfg in SAMPLE_APPS.items():
            print(f"  {name:12s}  port={cfg['port']}  {cfg['description']}")
        print()
        return

    selected = [a.strip() for a in args.apps.split(",") if a.strip() in SAMPLE_APPS]
    if not selected:
        print("No valid apps specified. Use --list to see options.")
        sys.exit(1)

    # Clean up ports
    ports = [SAMPLE_APPS[n]["port"] for n in selected]
    print(f"\n[launcher] Clearing ports: {ports}")
    _kill_ports(ports)
    time.sleep(0.5)

    # Start apps
    print(f"\n[launcher] Starting {len(selected)} service(s):")
    procs: list[subprocess.Popen] = []
    for name in selected:
        cfg = SAMPLE_APPS[name]
        proc = _start_app(name, cfg)
        procs.append(proc)

    # Wait for readiness
    print("\n[launcher] Waiting for services to become reachable...")
    for name, proc in zip(selected, procs):
        port = SAMPLE_APPS[name]["port"]
        ok = wait_for_readiness(name, port)
        if not ok:
            print(f"  ✗ [{name}] did NOT start on port {port} (check logs below)")
            # Try to read some output from the failed process
            try:
                out, _ = proc.communicate(timeout=1)
                print(f"--- [{name}] LOGS ---\n{out.decode('utf-8', errors='replace')}\n-------------------")
            except Exception as e:
                print(f"  Could not retrieve logs: {e}")

    print("\n[launcher] All services running. Press Ctrl+C to stop.\n")
    print("  Service URLs:")
    for name in selected:
        port = SAMPLE_APPS[name]["port"]
        print(f"    {name:12s}  http://127.0.0.1:{port}/")
    print()

    # Block until interrupted
    def _shutdown(sig, frame):
        print("\n[launcher] Shutting down...")
        for p in procs:
            p.terminate()
        time.sleep(2)
        for p in procs:
            if p.poll() is None:
                p.kill()
        sys.exit(0)

    signal.signal(signal.SIGINT,  _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    while True:
        time.sleep(1)
        for p in procs:
            p.poll()


if __name__ == "__main__":
    main()
