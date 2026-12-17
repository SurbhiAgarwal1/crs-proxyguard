# LFX OpenSSF Winter 2027 Mentorship Proposal — `crs-proxyguard`

**Project:** OSS-CRS — Creating a Cyber Reasoning System for Finding or Fixing Vulnerabilities in OSS  
**Upstream Framework:** [https://github.com/ossf/oss-crs](https://github.com/ossf/oss-crs)  
**Mentor:** Andrew Chin (`@azchin`)  
**Proposed CRS:** `crs-proxyguard` (Specialized Reverse-Proxy Cyber Reasoning System)  
**Primary Target:** NGINX (`src/http/v2/` — HTTP/2 Binary Framing, HPACK Header Parsing & Stream State Machine)  
**Prototype Repository:** [https://github.com/SurbhiAgarwal1/crs-proxyguard](https://github.com/SurbhiAgarwal1/crs-proxyguard)

---

## 1. Motivation & Problem Statement

Reverse proxies such as **NGINX**, **Envoy**, and **HAProxy** sit at the internet edge of modern cloud infrastructure. Recent high-severity NGINX advisories — including **CVE-2023-44487** (HTTP/2 Rapid Reset), **CVE-2026-123007** (HTTP/2 `send_window` integer underflow / heap overflow), **CVE-2026-123633** (HTTP/2 connection draining use-after-free), and **CVE-2026-42926** (HTTP/2 request injection in `ngx_http_proxy_module`) — show that stateful binary HTTP/2 parsing and stream-lifecycle accounting remain a high-impact vulnerability surface.

Generic byte-level fuzzers struggle to reach deep NGINX HTTP/2 handlers because unstructured mutations are immediately rejected at the 24-byte RFC 9113 connection preface (`PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n`) and initial `SETTINGS` framing checks. **`crs-proxyguard`** addresses this by combining NGINX-specific static attack-surface analysis with deterministic, structure-aware HTTP/2 + HPACK frame-sequence generation inside the **OpenSSF OSS-CRS** ecosystem.

---

## 2. System Architecture (Mermaid)

```mermaid
flowchart TD
    subgraph OSSCRS["OpenSSF OSS-CRS Orchestrator"]
        PREP["oss-crs prepare (build.hcl)"]
        BUILD["oss-crs build-target (ASAN NGINX)"]
        RUN["oss-crs run (crs.yaml)"]
        PREP --> BUILD --> RUN
    end

    subgraph LOCAL["Local Isolated Research Environment (127.0.0.1 Only)"]
        CLI["crs-proxyguard CLI & CampaignOrchestrator"]
        ANA["NginxHttp2Analyzer (src/http/v2/ C Graph)"]
        GEN["Http2TestGenerator + RFC 7541 HPACK Codec"]
        EXEC["TcpFrameRunner + Health Monitor"]
        NGINX["Dockerized NGINX Target (nginx:1.27-alpine h2c)"]
        EVID["Structured Evidence & Corpus (JSON / MD / .bin)"]

        CLI --> ANA
        CLI --> GEN
        GEN --> EXEC
        EXEC -->|"TCP 127.0.0.1:18080 (h2c)"| NGINX
        NGINX -->|"HTTP/2 Frames & /healthz"| EXEC
        EXEC --> EVID
    end

    subgraph LIBCRS["libCRS Integration Boundary"]
        ADAPT["LibCRSAdapter (submit / fetch / download-source)"]
    end

    subgraph DEMO["Safe Read-Only Demo Viewer (Dockerfile.demo)"]
        VIEW["crs demo-server (GET /health, /, /api/reports)"]
    end

    RUN -->|"OSS_CRS_* env"| CLI
    EVID --> ADAPT
    ADAPT -->|"seeds, PoVs, reports"| OSSCRS
    EVID -.->|"Read-Only Saved Reports"| VIEW
```

---

## 3. Execution & OSS-CRS Lifecycle Flow

```mermaid
sequenceDiagram
    participant User as Researcher / OSS-CRS
    participant Orch as CampaignOrchestrator
    participant Gen as Http2TestGenerator
    participant Target as Docker NGINX (127.0.0.1)
    participant LibCRS as LibCRSAdapter

    User->>Orch: Start campaign (configs/default.yaml or oss-crs run)
    Orch->>Gen: Generate deterministic HTTP/2 + HPACK suite (seed=42)
    Gen-->>Orch: 22 structured binary test cases + corpus_manifest.json
    Orch->>Target: Start isolated container & verify /healthz (200 OK)
    loop For each TestCase
        Orch->>Target: Send binary HTTP/2 frame sequence over h2c
        Target-->>Orch: SETTINGS / HEADERS / PING / GOAWAY / RST_STREAM
        Orch->>Target: Post-test /healthz check
    end
    Orch->>Orch: Classify (clean_pass / expected_protocol_anomaly / inconclusive / confirmed)
    Orch->>Orch: Write campaign_report.{json,md} & evidence.{json,md}
    opt Running inside OSS-CRS container
        Orch->>LibCRS: libCRS submit seed / pov / report
    end
    Orch->>Target: Stop & remove isolated container
```

---

## 4. What Is Already Implemented & Verified (Pre-Mentorship Prototype)

To demonstrate technical feasibility and alignment with `ossf/oss-crs`, a working proof-of-concept has already been implemented and verified:

| Component | Status | Verification Evidence |
|---|---|---|
| **OSS-CRS Manifests & Adapter** | Implemented & Schema-Verified | `oss-crs/crs.yaml` and `oss-crs/compose.local.yaml` validated directly against upstream `oss_crs.src.config.crs.CRSConfig` and `CRSComposeConfig`. `LibCRSAdapter` wraps `submit`, `fetch`, `download-build-output`, `download-source`, and `register-log-dir`. |
| **NGINX `src/http/v2/` Static Analyzer** | Implemented | Extracts `ngx_http_v2_state_*` handlers, `state.handler` transitions, `NGX_HTTP_V2_*_FRAME` dispatchers, and static indicators into JSON graphs. |
| **Structure-Aware HTTP/2 & HPACK Generator** | Implemented | RFC 7541 HPACK codec + 22 deterministic test cases (baselines, frame-size/padding boundaries, HPACK index/truncation/pseudo-header errors, stream-state & `WINDOW_UPDATE` overflow boundaries) with `.bin` corpus persistence and CLI `replay`. |
| **Live Isolated Dockerized NGINX Execution** | Implemented & Executed | Executed all 22 test cases against live `nginx:1.27-alpine` (`h2c` on `127.0.0.1:18080`). Observed `clean_pass: 7`, `expected_protocol_anomaly: 15`, `confirmed_vulnerability: 0` (saved in `reports/proxyguard-phase3-smoke-e06f0d6d/`). |
| **Read-Only Demonstration Viewer** | Implemented & Container-Verified | `crs/demo_server.py` + `Dockerfile.demo` verified on Docker (`GET /health`, `GET /api/reports`, `405` on mutations, `testing_endpoints_exposed: false`). |
| **Automated Test Suite** | Passing | `pytest -v`: **26 passed, 0 failed, 0 warnings**. |

---

## 5. Mentorship Execution Plan (12-Week Roadmap)

1. **Weeks 1–3 — Upstream OSS-CRS End-to-End Integration & ASAN NGINX Build:**
   - Run `uv run oss-crs prepare`, `build-target`, and `run` end-to-end against `google/oss-fuzz/projects/nginx` with AddressSanitizer/UBSan instrumentation.
   - Upgrade `NginxHttp2Analyzer` from regex to **`tree-sitter-c`** for full C AST call-graph extraction.
2. **Weeks 4–6 — Coverage-Guided Structure-Aware Fuzzing & Triage (`crs/triage/`):**
   - Integrate structure-aware HTTP/2 mutations with libFuzzer/AFL++ coverage feedback.
   - Implement `crs/triage/` with explicit finding states (`potential`, `reproduced`, `unconfirmed`, `invalidated`), stack-trace/ASAN deduplication, and independent multi-run reproduction.
3. **Weeks 7–9 — Optional LLM-Assisted Reasoning (`crs/reasoning/`):**
   - Connect to OSS-CRS's LiteLLM proxy (`OSS_CRS_LLM_API_URL` / `OSS_CRS_LLM_API_KEY_FILE`) to prioritize high-risk `src/http/v2/` paths and suggest targeted frame-sequence mutations while keeping deterministic verification strictly separate.
4. **Weeks 10–12 — Evaluation, Benchmarking & Secondary Proxy Extensibility (`crs/evaluation/`):**
   - Run reproducible experiments comparing **Baseline (unstructured fuzzing)** vs. **ProxyGuard (structure-aware)** vs. **ProxyGuard + LLM** on throughput, state-handler coverage, and unique crashes/anomalies.
   - Document extension path to HAProxy / Envoy and submit clean integration docs to OSS-CRS.

---

## 6. Responsible Security Research & Honest Limitations

- All testing runs exclusively against local loopback (`127.0.0.1`) isolated containers; public/production scanning is prevented by input validation.
- No CVEs or vulnerability discoveries are fabricated; uninstrumented NGINX release runs distinguish clean RFC 9113 `GOAWAY`/`RST_STREAM` rejections (`expected_protocol_anomaly`) from real crashes (`confirmed_vulnerability`).
- Any genuine zero-day discovered during mentorship will follow coordinated responsible disclosure.
