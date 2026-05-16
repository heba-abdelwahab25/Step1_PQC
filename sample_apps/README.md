# Sample Apps — Hybrid Classical PQC

Five self-contained Flask web apps, each demonstrating a different use-case for the hybrid PQC system. Every app:

- Runs independently on its own port
- Emits CBOM telemetry to the Observer (`/api/cboom/events`)
- Uses a **different** Kyber variant / algorithm combination (see table below)
- Exposes both a browser UI and a JSON API (`/api/*`) for the proxy to target
- Has a local `crypto_audit` table mirroring the CBOM events

---

## App Registry

| App | Port | Key Exchange | Cipher | Signature | Use-Case |
|-----|------|-------------|--------|-----------|----------|
| `banking_app` | 5001 | Kyber-ML_KEM_768 | AES-256-GCM | CRYSTALS-Dilithium (ML-DSA-65) | Financial transfers |
| `healthcare_app` | 5002 | Kyber-ML_KEM_1024 | AES-256-GCM | CRYSTALS-Dilithium (ML-DSA-87) | Patient records (HIPAA-style) |
| `messaging_app` | 5003 | Kyber-ML_KEM_512 | AES-256-GCM | CRYSTALS-Dilithium (ML-DSA-65) | E2E encrypted chat |
| `file_vault_app` | 5004 | Kyber-ML_KEM_768 | AES-256-GCM | — | Encrypted file storage + SHA-3-256 |
| `iot_gateway_app` | 5005 | Kyber-ML_KEM_512 | ChaCha20-Poly1305 | XMSS (hash-based) | IoT device management |

**Existing server** (pre-existing): port 5000, RSA-2048 + AES-256-GCM

---

## Directory Structure

```
sample_apps/
├── requirements.txt          # shared deps for all apps
├── banking_app/
│   ├── app/
│   │   ├── __init__.py       # Flask factory + CBOM hooks
│   │   ├── models.py         # User, Account, Transaction, CryptoAuditLog
│   │   ├── routes.py         # auth + main blueprints
│   │   └── templates/        # Jinja2 HTML
│   ├── certs/                # place banking.crt / banking.key here for TLS
│   ├── requirements.txt
│   └── run.py                # entrypoint
├── healthcare_app/
│   ├── certs/
│   ├── requirements.txt
│   └── run.py                # all-in-one (models + routes + templates)
├── messaging_app/
│   ├── certs/
│   ├── requirements.txt
│   └── run.py
├── file_vault_app/
│   ├── certs/
│   ├── requirements.txt
│   └── run.py
└── iot_gateway_app/
    ├── certs/
    ├── requirements.txt
    └── run.py
```

---

## Quick Start

### 1. Install dependencies

```bash
pip install -r sample_apps/requirements.txt
```

### 2. Start all apps

```bash
python run_sample_apps.py
```

### 3. Start a specific app

```bash
python run_sample_apps.py --apps banking,healthcare
```

### 4. Start individually

```bash
BANKING_PORT=5001 python sample_apps/banking_app/run.py
HEALTHCARE_PORT=5002 python sample_apps/healthcare_app/run.py
MESSAGING_PORT=5003 python sample_apps/messaging_app/run.py
FILEVAULT_PORT=5004 python sample_apps/file_vault_app/run.py
IOT_PORT=5005 python sample_apps/iot_gateway_app/run.py
```

---

## CBOM Telemetry

Each app POSTs to `$SERVER_CBOM_URL` (default: `http://127.0.0.1:5600/api/cboom/events`) on every crypto operation:

```json
{
  "event_id": "uuid",
  "source": "banking_app",
  "event_type": "crypto_operation",
  "timestamp": "2026-01-27T21:00:00Z",
  "crypto_algorithm": "Kyber-ML_KEM_768+AES-256-GCM",
  "key_length": 256,
  "library_tool": "pycryptodome+kyber-py",
  "cert_type": "X.509",
  "pqc_support": true,
  "quantum_ready": true,
  "operation": "encrypt",
  "status": "success"
}
```

Set `CBOM_INGEST_TOKEN=<token>` to match the Observer's `OBSERVER_TOKEN`.

---

## API Endpoints (all apps)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/health` | GET | App status + crypto config |
| `/api/crypto_audit` | GET | Local crypto event log |
| `/api/<resource>` | GET/POST | App-specific (accounts, records, messages, files, devices) |

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `SERVER_CBOM_URL` | `http://127.0.0.1:5600/api/cboom/events` | Observer ingest URL |
| `CBOM_INGEST_TOKEN` | *(empty)* | Auth token for Observer |
| `BANKING_PORT` | 5001 | Banking app port |
| `HEALTHCARE_PORT` | 5002 | Healthcare app port |
| `MESSAGING_PORT` | 5003 | Messaging app port |
| `FILEVAULT_PORT` | 5004 | File vault app port |
| `IOT_PORT` | 5005 | IoT gateway port |
| `BANKING_CRYPTO_ALG` | `Kyber-ML_KEM_768+AES-256-GCM` | Override algorithm label |
| `SECRET_KEY` | *(dev default)* | Flask session secret (set in production) |

---

## TLS Certificates

Place self-signed certs in each app's `certs/` folder:

```bash
# Example: generate for banking_app (use the proxy CA for consistency)
openssl req -x509 -newkey rsa:2048 -nodes \
  -keyout sample_apps/banking_app/certs/banking.key \
  -out sample_apps/banking_app/certs/banking.crt \
  -days 365 -subj "/CN=banking.local"
```

If no certs are found the app starts without TLS (fine for local development behind the proxy).

---

## Integration with the Proxy (Step 2 preview)

The proxy will route to each app based on the `Host` header or a path prefix:

```
Client → Proxy (port 7000)
           ├── /banking/    → banking_app  :5001
           ├── /health/     → healthcare_app :5002
           ├── /msg/        → messaging_app :5003
           ├── /vault/      → file_vault_app :5004
           ├── /iot/        → iot_gateway_app :5005
           └── /            → server (original) :5000
```

This routing configuration will be added in Step 2.
