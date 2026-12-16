# `crs-proxyguard` Deployment & Verification Guide

`crs-proxyguard` strictly separates **local security research execution** from **safe read-only demonstration hosting**.

---

## 1. Environment Separation Policy

| Environment | Components Included | Network Exposure |
|---|---|---|
| **A. Local Research Environment** | Dockerized NGINX (`docker/nginx/`), `TcpFrameRunner`, `Http2TestGenerator`, `CampaignOrchestrator`, `oss-crs/` integration | **Strictly local loopback (`127.0.0.1`) only.** Never exposed publicly. |
| **B. Read-Only Demonstration Environment** | `crs/demo_server.py` (`Dockerfile.demo`) serving `/health`, `/`, and `/api/reports` from saved static `reports/` | Safe for controlled demonstration hosting. **Zero** Docker control, **zero** test execution, **zero** mutating HTTP methods (`POST`/`PUT`/`DELETE` return `405`). |

---

## 2. Local Research Setup & Execution

### Prerequisites
- Python 3.11+
- Docker Desktop / Docker Engine (running)

### Install & Verify Locally

```bash
cd crs-proxyguard
pip install -e ".[dev]"
python -m pytest -v
```

### Run Isolated Local NGINX Campaign

```bash
# 1. Verify OSS-CRS manifest and local Docker daemon
python -m crs validate-crs-yaml
python -m crs check-target --config configs/default.yaml

# 2. Run the full 22-case HTTP/2 + HPACK campaign against local Dockerized NGINX
python -m crs run --config configs/default.yaml

# 3. Replay any saved test case deterministically
python -m crs replay --corpus reports/<campaign_id>/corpus --test-id h2-hpack-001 --host 127.0.0.1 --port 18080
```

### Run the 3-Minute Mentor Review Script (Windows PowerShell)

```powershell
.\scripts\demo.ps1
```

---

## 3. Running the Read-Only Demonstration Viewer

### Local Python Execution

```bash
python -m crs demo-server --host 127.0.0.1 --port 8000
```

Verify endpoints:
- `GET http://127.0.0.1:8000/health` → `200 OK` JSON with `"testing_endpoints_exposed": false`
- `GET http://127.0.0.1:8000/` → Read-only HTML dashboard of saved campaign evidence
- `GET http://127.0.0.1:8000/api/reports` → Read-only JSON list of saved campaigns
- `GET http://127.0.0.1:8000/api/reports/<campaign_id>` → Read-only `evidence.json`

### Containerized Read-Only Demo Build (`Dockerfile.demo`)

```bash
docker build -f Dockerfile.demo -t crs-proxyguard-demo:0.1.0 .
docker run --rm -p 127.0.0.1:8080:8080 crs-proxyguard-demo:0.1.0
```

### Cloud Run Deployment (Optional, Requires Explicit Approval & Billing/IAM)

`Dockerfile.demo` is ready for stateless container hosting (e.g., Google Cloud Run) using `PORT=8080` and `HOST=0.0.0.0`:

```bash
gcloud run deploy crs-proxyguard-demo \
  --source . \
  --region us-central1 \
  --allow-unauthenticated
```

*(Note: Ensure `Dockerfile.demo` is selected or copied as `Dockerfile` in a dedicated demo build context so `docker/nginx/` is never deployed.)*

---

## 4. Environment Variables (No Hardcoded Secrets)

| Variable | Default | Purpose |
|---|---|---|
| `PROXYGUARD_MODE` | `standalone` | `standalone` or `oss-crs` |
| `PROXYGUARD_NGINX_VERSION` | `1.27-alpine` | Configurable local NGINX Docker tag |
| `PROXYGUARD_HTTP2_PORT` | `18080` | Local loopback HTTP/2 (`h2c`) port |
| `PROXYGUARD_HEALTH_PORT` | `18081` | Local loopback `/healthz` port |
| `HOST` / `PORT` | `127.0.0.1` / `8000` | Read-only demo server bind address |
| `OSS_CRS_LLM_API_URL` / `OSS_CRS_LLM_API_KEY_FILE` | unset | Optional LiteLLM proxy injected by OSS-CRS |
