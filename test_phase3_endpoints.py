import requests

def test_endpoint(name, url, method='GET', data=None):
    try:
        if method == 'POST':
            r = requests.post(url, data=data, timeout=2)
        else:
            r = requests.get(url, timeout=2)
        print(f"[{name}] {method} {url} -> {r.status_code}")
    except Exception as e:
        print(f"[{name}] {method} {url} -> ERROR: {e}")

if __name__ == "__main__":
    print("Testing endpoints directly on services:")
    test_endpoint("banking", "http://127.0.0.1:5001/transaction", method="POST")
    test_endpoint("messaging", "http://127.0.0.1:5003/poll")
    test_endpoint("filevault_upload", "http://127.0.0.1:5004/upload", method="POST")
    test_endpoint("filevault_download", "http://127.0.0.1:5004/download/test.txt")
    test_endpoint("iot", "http://127.0.0.1:5005/telemetry")
    test_endpoint("healthcare", "http://127.0.0.1:5002/records/123")
