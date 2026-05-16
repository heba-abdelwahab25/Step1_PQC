import requests
import time
import subprocess
import sys

# We'll use start_all_services.py to launch everything for a full test
print("[test] Starting all services via launcher...")
launcher = subprocess.Popen([sys.executable, "start_all_services.py"], 
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

# Wait for the launcher to report all services are ready
ready_count = 0
start_time = time.time()
while ready_count < 6 and time.time() - start_time < 30:
    line = launcher.stdout.readline()
    if not line: break
    print(f"  {line.strip()}")
    if "ready  →" in line:
        ready_count += 1

time.sleep(2) # Final buffer

services = ["banking", "healthcare", "messaging", "filevault", "iot"]
gateway_url = "http://127.0.0.1:8000"

print("\n" + "="*40)
print("GATEWAY ROUTING VERIFICATION")
print("="*40)

for svc in services:
    url = f"{gateway_url}/{svc}/health"
    print(f"Requesting: {url}")
    try:
        resp = requests.get(url, timeout=5)
        print(f"  Response Code: {resp.status_code}")
        print(f"  Response Body: {resp.json()}")
        if resp.status_code == 200 and resp.json().get("status") == "ok":
            print(f"  RESULT: PASS")
        else:
            print(f"  RESULT: FAIL (Unexpected response)")
    except Exception as e:
        print(f"  RESULT: FAIL (Error: {e})")
    print("-" * 20)

print("\n[test] Shutting down services...")
launcher.terminate()
launcher.wait()
print("[test] Done.")
