import requests
import subprocess
import time
import sys

procs = []
try:
    print("Starting services...")
    procs.append(subprocess.Popen(["./venv/bin/python", "gateway/app.py"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    procs.append(subprocess.Popen(["./venv/bin/python", "services/banking_service/run.py"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    procs.append(subprocess.Popen(["./venv/bin/python", "services/healthcare_service/run.py"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    procs.append(subprocess.Popen(["./venv/bin/python", "services/messaging_service/run.py"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    procs.append(subprocess.Popen(["./venv/bin/python", "services/file_vault_service/run.py"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    procs.append(subprocess.Popen(["./venv/bin/python", "services/iot_gateway_service/run.py"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    
    time.sleep(3) # Wait for startup

    endpoints = {
        "Gateway": 8000,
        "Banking": 5001,
        "Healthcare": 5002,
        "Messaging": 5003,
        "File Vault": 5004,
        "IoT Gateway": 5005
    }

    for name, port in endpoints.items():
        try:
            r = requests.get(f"http://127.0.0.1:{port}/health", timeout=2)
            print(f"{name} ({port}): {r.status_code} -> {r.json()}")
        except Exception as e:
            print(f"{name} ({port}): Error - {e}")

finally:
    print("Shutting down...")
    for p in procs:
        p.terminate()
