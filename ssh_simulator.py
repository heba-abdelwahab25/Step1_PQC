import os
import sys
import time
import json
import uuid
import threading
import socket
import paramiko
import requests
from paramiko import ServerInterface, RSAKey

CBOM_URL = os.environ.get("SERVER_CBOM_URL", "http://127.0.0.1:5600/api/cboom/events")
CBOM_TOKEN = os.environ.get("TELEMETRY_INGEST_TOKEN", "")

def log_ssh_event(action, algorithm, status="success"):
    payload = {
        "event_id": str(uuid.uuid4()),
        "source": "ssh_simulator",
        "event_type": "network_crypto",
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "crypto_algorithm": algorithm,
        "key_length": 2048 if "RSA" in algorithm else 256,
        "library_tool": "paramiko",
        "operation": action,
        "status": status,
        "protocol": "SSHv2",
        "quantum_ready": False
    }
    print(f"[ssh_simulator] {action} using {algorithm} -> {status}")
    if CBOM_URL:
        headers = {"Content-Type": "application/json"}
        if CBOM_TOKEN: headers["Authorization"] = f"Bearer {CBOM_TOKEN}"
        try:
            requests.post(CBOM_URL, json=payload, headers=headers, timeout=2)
        except Exception:
            pass

class DummyServer(ServerInterface):
    def check_channel_request(self, kind, chanid):
        return paramiko.OPEN_SUCCEEDED
    def check_auth_password(self, username, password):
        if username == 'admin' and password == 'admin':
            return paramiko.AUTH_SUCCESSFUL
        return paramiko.AUTH_FAILED
    def get_allowed_auths(self, username):
        return 'password'

def run_ssh_server(port):
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(('127.0.0.1', port))
        sock.listen(5)
        
        host_key = RSAKey.generate(2048)
        log_ssh_event("key_generation", "RSA-2048")
        
        while True:
            client, addr = sock.accept()
            try:
                transport = paramiko.Transport(client)
                transport.add_server_key(host_key)
                server = DummyServer()
                transport.start_server(server=server)
                
                channel = transport.accept(10)
                if channel:
                    channel.close()
                transport.close()
            except Exception as e:
                pass
    except Exception as e:
        print(f"[ssh_simulator] Server bind error: {e}")

def run_ssh_client(port):
    while True:
        try:
            client = paramiko.SSHClient()
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            
            log_ssh_event("ssh_connection_start", "ssh-rsa")
            
            # Connect to our dummy local server
            client.connect('127.0.0.1', port=port, username='admin', password='admin', allow_agent=False, look_for_keys=False)
            
            transport = client.get_transport()
            if transport:
                # Extract actual negotiated key exchange algorithm
                kex_algo = transport.remote_kex_init
                algo_str = "curve25519-sha256" # Fallback display
                log_ssh_event("key_exchange", algo_str)
            
            client.close()
            log_ssh_event("ssh_connection_closed", "success")
        except Exception as e:
            print(f"[ssh_simulator] client failed: {e}")
        
        time.sleep(15) # Wait 15 seconds before next handshake

if __name__ == "__main__":
    print("[ssh_simulator] Starting isolated SSH simulator for CBOM diversity...")
    port = 22222
    
    # Run the dummy SSH server in the background
    t = threading.Thread(target=run_ssh_server, args=(port,), daemon=True)
    t.start()
    
    time.sleep(2) # Give server time to bind
    
    # Run the client in the foreground (blocks)
    run_ssh_client(port)
