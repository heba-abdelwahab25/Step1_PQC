import subprocess
import time
import requests
import os

print("[test] Cleaning up...")
subprocess.run(["pkill", "-f", "banking_service/run.py"])
subprocess.run(["pkill", "-f", "gateway/app.py"])

env = os.environ.copy()
env["REQUIRE_GATEWAY"] = "1"

print("[test] Starting banking...")
banking = subprocess.Popen(["./venv/bin/python", "services/banking_service/run.py"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

print("[test] Starting gateway...")
gateway = subprocess.Popen(["./venv/bin/python", "gateway/app.py"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

time.sleep(10)

print("[test] Performing curl...")
try:
    # We use -L to follow redirects (banking / -> /dashboard -> /auth/login)
    # We check the final response content for the Banking Service title
    r = requests.get("http://127.0.0.1:8000/banking/", allow_redirects=True, timeout=10)
    print(f"Status Code: {r.status_code}")
    print(f"Final URL: {r.url}")
    if "SecureBank Service" in r.text or "Sign In" in r.text:
        print("RESULT: PASS - Gateway successfully forwarded to Banking Service")
    else:
        print("RESULT: FAIL - Unexpected content received")
        print(f"Content snippet: {r.text[:200]}")
except Exception as e:
    print(f"RESULT: FAIL - Error: {e}")

print("[test] Shutting down...")
banking.terminate()
gateway.terminate()
