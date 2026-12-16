# `crs-proxyguard` Architecture

`crs-proxyguard` is a modular Python Cyber Reasoning System (CRS) research prototype specializing in **NGINX HTTP/2** binary framing, HPACK header parsing, and stream state-machine anomalies, designed for compatibility with OpenSSF [OSS-CRS](https://github.com/ossf/oss-crs).

---

## 1. High-Level System Architecture

`crs-proxyguard` separates **local vulnerability research** from **read-only demonstration viewing**:

```mermaid
flowchart TD
    subgraph LOCAL["A. Local Isolated Research Environment (127.0.0.1 Only)"]
        CLI["CLI / CampaignOrchestrator"]
        ANA["NGINX HTTP/2 Analyzer (src/http/v2/)"]
        GEN["HTTP/2 + HPACK Test-Case Generator"]
        RUN["TcpFrameRunner & Health Monitor"]
        NGX["Dockerized NGINX (1.27-alpine, h2c)"]
        REP["reports/ (JSON, Markdown, .bin corpus)"]
        LIB["LibCRSAdapter (libCRS submit / fetch)"]

        CLI --> ANA
        CLI --> GEN
        GEN --> RUN
        RUN -->|"127.0.0.1:18080 (h2c)"| NGX
        NGX -->|"Frames + /healthz"| RUN
        RUN --> REP
        REP --> LIB
    end

    subgraph DEMO["B. Safe Read-Only Demonstration Environment (Dockerfile.demo)"]
        SRV["crs demo-server (GET /health, /, /api/reports)"]
    end

    REP -.->|"Read-Only Saved Reports"| SRV
```

```text
┌────────────────────────────────────────────────────────────────────────────┐
│                   A. Local Isolated Research Environment                   │
│                         (Loopback 127.0.0.1 Only)                          │
│                                                                            │
│   ┌──────────────┐   ┌──────────────────┐   ┌──────────────────────────┐   │
│   │  CLI / Core  │──▶│  NGINX Analyzer  │   │  HTTP/2 + HPACK          │   │
│   │ Orchestrator │   │  (src/http/v2/)  │   │  Test-Case Generator     │   │
│   └──────┬───────┘   └──────────────────┘   └────────────┬─────────────┘   │
│          │                                               │                 │
│          ▼                                               ▼                 │
│   ┌──────────────┐   TCP/h2c (127.0.0.1:18080)  ┌──────────────────────┐   │
│   │TcpFrameRunner│─────────────────────────────▶│ Dockerized NGINX     │   │
│   │& Health Check│◀─────────────────────────────│ (1.27-alpine, h2c)   │   │
│   └──────┬───────┘   /healthz (127.0.0.1:18081) └──────────────────────┘   │
│          │                                                                 │
│          ▼                                                                 │
│   reports/<campaign_id>/  (campaign_report.{json,md}, evidence.{json,md},  │
│                            corpus/*.bin, attack_surface.json)              │
│          │                                                                 │
│          ▼ (when running inside OSS-CRS container)                         │
│   LibCRSAdapter ──▶ libCRS submit (seed, pov, report)                      │
└────────────────────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────────────────────┐
│                B. Safe Read-Only Demonstration Environment                 │
│                    (Dockerfile.demo / crs demo-server)                     │
│                                                                            │
│   GET /health                ──▶ Health & manifest validity JSON           │
│   GET /                      ──▶ Read-only HTML summary of saved reports   │
│   GET /api/reports           ──▶ Read-only list of saved campaigns         │
│   GET /api/reports/<id>      ──▶ Read-only evidence.json (path-safe)       │
│   POST/PUT/DELETE            ──▶ 405 Method Not Allowed                    │
│                                                                            │
│   No Docker CLI, no NGINX target, no fuzzing/execution endpoints.          │
└────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Module Responsibilities

| Module | Status | Responsibility |
|---|---|---|
| `crs/core/` | Implemented | Pydantic schemas (`CampaignConfig`, `TestCase`, `ExecutionResult`, `EvidenceRecord`, `DetectionClassification`), YAML/env config loader, and `CampaignOrchestrator`. |
| `crs/analyzer/` | Implemented | Static C source analyzer (`NginxHttp2Analyzer`) for NGINX `src/http/v2/` emitting a machine-readable JSON graph of state handlers, transitions, frame dispatchers, and static indicators. |
| `crs/generator/` | Implemented | RFC 7541 HPACK codec (`hpack.py`) and deterministic seeded HTTP/2 frame sequence generator (`Http2TestGenerator`, 22 structured baseline + boundary test cases) with `.bin` + `corpus_manifest.json` persistence. |
| `crs/executor/` | Implemented | Isolated local Docker NGINX manager (`NginxTargetManager`) and raw TCP/HTTP2 binary frame runner (`TcpFrameRunner`) with RFC 9113 frame response parsing. |
| `crs/integration/` | Implemented | `OSSCRSEnvironment`, `LibCRSAdapter` (`submit`, `fetch`, `download-build-output`, `download-source`, `register-log-dir`), and `oss-crs/crs.yaml` validator. |
| `crs/demo_server.py` | Implemented | Strictly read-only HTTP server exposing `/health`, `/`, and `/api/reports` for safe demonstration. |
| `crs/triage/` | Planned | Finding lifecycle (`potential` → `reproduced` / `unconfirmed` / `invalidated`), crash deduplication, and ASAN/UBSan log parsing. |
| `crs/reasoning/` | Planned | Optional LLM-assisted analysis & mutation suggestions (via `OSS_CRS_LLM_API_URL` or provider env vars) with deterministic fallback. |
| `crs/evaluation/` | Planned | Repeatable baseline vs. ProxyGuard comparison benchmarks and metrics. |

---

## 3. Evidence & Classification Integrity

Every executed test case produces an `EvidenceRecord` with an explicit `DetectionClassification`:

- `clean_pass` — Valid baseline or extension frame accepted cleanly while target remains healthy.
- `expected_protocol_anomaly` — Malformed frame, HPACK error, or stream-state violation cleanly rejected with RFC 9113 `GOAWAY` / `RST_STREAM` while target remains healthy.
- `confirmed_vulnerability` — Assigned **only** when a crash or abnormal termination is independently reproduced (never fabricated).
- `failed_test` — Connection failure or unexpected rejection of a valid baseline.
- `inconclusive` — Timeout or unverified abnormal termination awaiting deterministic reproduction.
