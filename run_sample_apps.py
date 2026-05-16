"""
run_sample_apps.py
==================
Starts all five sample applications in separate threads/processes.
Each app is self-contained and communicates with the Observer via CBOM telemetry.

Usage:
    python run_sample_apps.py [--apps banking,healthcare,messaging,filevault,iot]
    python run_sample_apps.py --list
    python run_sample_apps.py --apps banking        # start only banking
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

# ─── App registry ──────────────────────────────────────────────────────────
SAMPLE_APPS: dict[str, dict] = {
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


def _wait_for_port(port: int, retries: int = 40, delay: float = 0.5) -> bool:
    import socket
    for _ in range(retries):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except (OSError, ConnectionRefusedError):
            time.sleep(delay)
    return False


def _start_app(name: str, cfg: dict) -> subprocess.Popen:
    script = BASE_DIR / cfg["module"]
    env = {**os.environ, cfg["port_env"]: str(cfg["port"])}
    proc = subprocess.Popen(
        [sys.executable, str(script)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    print(f"  ↳ [{name}] PID={proc.pid}  port={cfg['port']}  crypto={cfg['crypto_alg']}")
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
    parser = argparse.ArgumentParser(description="Run PQC sample apps")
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
    print(f"\n[launcher] Starting {len(selected)} sample app(s):")
    procs: list[subprocess.Popen] = []
    for name in selected:
        cfg = SAMPLE_APPS[name]
        proc = _start_app(name, cfg)
        procs.append(proc)

    # Wait for readiness
    print("\n[launcher] Waiting for apps to become reachable...")
    for name, proc in zip(selected, procs):
        port = SAMPLE_APPS[name]["port"]
        ok = _wait_for_port(port)
        if ok:
            print(f"  ✓ [{name}] ready  →  http://127.0.0.1:{port}/")
        else:
            print(f"  ✗ [{name}] did NOT start on port {port} (check logs)")

    print("\n[launcher] All apps running. Press Ctrl+C to stop.\n")
    print("  App URLs:")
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
