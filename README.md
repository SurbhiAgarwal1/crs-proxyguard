# crs-proxyguard

A specialized Cyber Reasoning System (CRS) proof-of-concept targeting **NGINX HTTP/2** reverse-proxy security.

## Technical Architecture

```mermaid
flowchart LR
    subgraph OSSCRS["OpenSSF OSS-CRS Boundary"]
        CFG["oss-crs/crs.yaml<br/>build.hcl & compose.local.yaml<br/>(Schema-Verified)"]
        ADAPT["LibCRSAdapter<br/>(submit / fetch / download)"]
    end

    subgraph PROTO["crs-proxyguard (Python 3.11+, 127.0.0.1 Only)"]
        ANA["NginxHttp2Analyzer<br/>(src/http/v2/ C Graph)"]
        GEN["Http2TestGenerator<br/>(RFC 7541 HPACK + 22 Cases)"]
        RUN["TcpFrameRunner +<br/>/healthz Monitor"]
        EVID["Structured Evidence<br/>(JSON / MD / .bin Corpus)"]
        ANA --> GEN --> RUN --> EVID
    end

    subgraph TARGET["Isolated Local Target"]
        NGX["Docker NGINX 1.27-alpine<br/>(h2c on 127.0.0.1:18080)"]
    end

    subgraph VIEW["Read-Only Verification"]
        DEMO["crs demo-server<br/>(Dockerfile.demo, 405 on writes)"]
        TEST["pytest Suite<br/>(26/26 Passing)"]
    end

    CFG --> PROTO
    RUN -->|"22 HTTP/2 Frame Sequences"| NGX
    NGX -->|"SETTINGS / GOAWAY / RST_STREAM"| RUN
    EVID --> ADAPT
    EVID -.-> DEMO

    style OSSCRS fill:#d2e5ea,stroke:#0c3455,stroke-width:2px,color:#0c3455
    style PROTO fill:#f4f8fa,stroke:#6897b8,stroke-width:2px,color:#0c3455
    style TARGET fill:#fff4d0,stroke:#0c3455,stroke-width:2px,color:#0c3455
    style VIEW fill:#0c3455,stroke:#0c3455,stroke-width:2px,color:#ffffff
    style DEMO fill:#ffffff,stroke:#0c3455,color:#0c3455
    style TEST fill:#ffffff,stroke:#0c3455,color:#0c3455
```

### Campaign Execution & OSS-CRS Lifecycle Flow

```mermaid
sequenceDiagram
    participant User as Researcher / OSS-CRS
    participant Orch as CampaignOrchestrator
    participant Gen as Http2TestGenerator
    participant Target as Docker NGINX (127.0.0.1)
    participant LibCRS as LibCRSAdapter

    User->>Orch: Start campaign (configs/default.yaml or oss-crs run)
    Orch->>Gen: Generate deterministic HTTP/2 + HPACK suite (seed=42)
    Gen-->>Orch: 22 binary test cases + corpus_manifest.json
    Orch->>Target: Start isolated container & verify /healthz (200 OK)
    loop For each TestCase
        Orch->>Target: Send raw HTTP/2 frame sequence over h2c
        Target-->>Orch: SETTINGS / HEADERS / PING / GOAWAY / RST_STREAM
        Orch->>Target: Post-test /healthz health check
    end
    Orch->>Orch: Classify (clean_pass / expected_protocol_anomaly / confirmed)
    Orch->>Orch: Write campaign_report.{json,md} & evidence.{json,md}
    opt Running inside OSS-CRS container
        Orch->>LibCRS: libCRS submit seed / pov / report
    end
    Orch->>Target: Stop & remove isolated container
```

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
