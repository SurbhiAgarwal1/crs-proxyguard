# crs-proxyguard

A specialized Cyber Reasoning System (CRS) proof-of-concept targeting **NGINX HTTP/2** reverse-proxy security, built for the LFX OpenSSF OSS-CRS mentorship.

## Documentation

- [Mentorship Proposal](docs/proposal.md) — LFX OpenSSF OSS-CRS proposal, Mermaid architecture/sequence diagrams, and 12-week roadmap
- [Architecture](docs/architecture.md) — System design, Mermaid diagram, environment separation, module responsibilities
- [Deployment & Verification Guide](docs/deployment.md) — Local research setup, read-only demo container, and Cloud Run deployment instructions
- [OSS-CRS Integration](docs/oss-crs-integration.md) — Verified upstream `ossf/oss-crs` lifecycle, `crs.yaml`, and `libCRS` contracts
- [Vulnerability Research](docs/vulnerability-research.md) — NGINX CVE analysis and HTTP/2 primary class selection

## Quick Start (Local Research Environment)

```bash
cd crs-proxyguard
pip install -e ".[dev]"
python -m pytest -v
```

### CLI Commands

```bash
# Validate OSS-CRS manifest against upstream schema rules
python -m crs validate-crs-yaml

# Check local Docker daemon availability and target config
python -m crs check-target --config configs/default.yaml

# Analyze NGINX HTTP/2 C source tree into a machine-readable JSON graph
python -m crs analyze --source-dir /path/to/nginx --output reports/attack_surface.json

# Generate deterministic HTTP/2 + HPACK corpus (.bin + corpus_manifest.json)
python -m crs generate --seed 42 --output-dir reports/corpus

# Run full 22-case HTTP/2 campaign against isolated local Dockerized NGINX (127.0.0.1 only)
python -m crs run --config configs/default.yaml

# Deterministically replay any saved corpus test case
python -m crs replay --corpus reports/<campaign_id>/corpus --test-id h2-hpack-001 --host 127.0.0.1 --port 18080

# Start strictly read-only demonstration report viewer (no testing endpoints exposed)
python -m crs demo-server --host 127.0.0.1 --port 8000
```

### 3-Minute Mentor Review Script (PowerShell)

```powershell
.\scripts\demo.ps1
```

## Verified Live Evidence

- **Live Dockerized NGINX 1.27-alpine (`h2c` HTTP/2) Campaign:** `reports/proxyguard-phase3-smoke-e06f0d6d/`
  - Executed: **22** deterministic HTTP/2 + HPACK + stream-state test cases
  - Results: `clean_pass: 7`, `expected_protocol_anomaly: 15`, `confirmed_vulnerability: 0` (NGINX stayed healthy across all 22 cases)
- **Local RFC 9113 Validator Fixture Campaign:** `reports/phase4-local-rfc9113-validation-36894b31/`
  - Executed: **22** test cases (`clean_pass: 4`, `expected_protocol_anomaly: 18`, `confirmed_vulnerability: 0`)

## Implemented vs. Planned Functionality

- **Implemented:** Modular Python CRS package & CLI, isolated local Docker NGINX `h2c` target manager, NGINX `src/http/v2/` static attack-surface analyzer, RFC 7541 HPACK codec, deterministic 22-case HTTP/2 generator with corpus replay, structured JSON/Markdown evidence pipeline, `oss-crs/crs.yaml` + `compose.local.yaml` + `libCRS` adapter, strictly read-only demonstration viewer (`crs/demo_server.py` + `Dockerfile.demo`), and 26 passing `pytest` tests.
- **Planned (Future Mentorship Work):** Finding triage & multi-run crash reproduction (`crs/triage/`), optional LLM-assisted reasoning (`crs/reasoning/`), baseline vs. ProxyGuard evaluation benchmarks (`crs/evaluation/`), ASAN-instrumented NGINX OSS-Fuzz build execution inside `oss-crs prepare` / `build-target` / `run`.

## Known Limitations

- Public cloud deployment of `Dockerfile.demo` (e.g., Google Cloud Run) requires explicit project/region/billing confirmation before publishing; local containerized deployment is verified via Docker.
- Standard uninstrumented NGINX release containers detect worker crashes, health-check failures, and protocol errors, not silent non-crashing memory errors (ASAN instrumentation is planned via the OSS-CRS builder stage).
- Full `uv run oss-crs prepare/build-target/run` against an OSS-Fuzz NGINX project checkout has not yet been executed end-to-end (upstream `CRSConfig` and `CRSComposeConfig` schema validation passed).
