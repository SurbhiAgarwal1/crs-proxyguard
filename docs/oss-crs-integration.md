# OSS-CRS Integration Architecture for `crs-proxyguard`

> **Status:** Architecture and integration design verified against upstream `ossf/oss-crs` repository source and documentation. Upstream integration artifacts (`oss-crs/crs.yaml`, `oss-crs/build.hcl`, container Dockerfiles) are **planned** for Phase 3+ and have not yet been executed end-to-end inside `oss-crs` CI.

---

## 1. Upstream `ossf/oss-crs` Architecture Overview

Inspection of the upstream `ossf/oss-crs` repository (`docs/design/architecture.md`, `docs/crs-development-guide.md`, `docs/config/crs.md`, `docs/design/libCRS.md`, and `oss_crs/src/config/crs.py`) confirms that OSS-CRS is a containerized orchestration framework for composing and running Cyber Reasoning Systems (CRSs) against [OSS-Fuzz](https://github.com/google/oss-fuzz)-compatible targets.

OSS-CRS is organized into three layers:

1. **CRS Compose (Orchestration Layer)** — Driven by `crs-compose.yaml` and the `oss-crs` CLI (`uv run oss-crs ...`). Manages local Docker Compose execution (with Azure deployment planned), CPU pinning (`cpuset`), memory caps (`memory`), and per-CRS LLM budgets (`llm_budget`).
2. **Isolated CRS Containers** — Each CRS consists of one or more named **modules** (containers) running on a private per-CRS Docker network plus a shared infrastructure network.
3. **`oss-crs-infra` (Shared Infrastructure)** — Provides:
   - **LiteLLM Proxy + PostgreSQL** (implemented): unified OpenAI-compatible LLM endpoint (`OSS_CRS_LLM_API_URL`), per-CRS API keys via Docker secret (`OSS_CRS_LLM_API_KEY_FILE`), dollar-denominated budget tracking, and `litellm-spend-report.json`. Supports `internal`, `external`, and `disabled` (`llm_config: null`) modes.
   - **Exchange Sidecar** (implemented): mediates inter-CRS artifact sharing by copying submissions from each CRS's write-only `SUBMIT_DIR` into global `EXCHANGE_DIR` and exposing read-only `FETCH_DIR` mounts to other CRSs.
   - **Builder & Runner Sidecars** (implemented, framework-injected): `oss-crs-builder-sidecar` and `oss-crs-runner-sidecar` provide ephemeral patch rebuilds (`apply-patch-build`), PoV verification (`run-pov`), and project test execution (`apply-patch-test`).
   - **Seed/PoV Deduplication & WebUI** (planned upstream).

---

## 2. Three-Phase Execution Lifecycle

Every CRS integrated with OSS-CRS participates in three deterministic CLI phases:

```text
  oss-crs prepare  ──▶  oss-crs build-target  ──▶  oss-crs run
```

| Phase | CLI Command | Framework Responsibility | CRS Responsibility |
|---|---|---|---|
| **1. Prepare** | `oss-crs prepare --compose-file <file>` | Pulls CRS repo (git URL or `local_path`), builds base images via `docker buildx bake`, builds `target_dependent: false` run images. | Provide `oss-crs/build.hcl` and base Dockerfiles. |
| **2. Build Target** | `oss-crs build-target --compose-file <file> --fuzz-proj-path <path>` | Builds the OSS-Fuzz target base image, executes each CRS `target_build_phase` container, and builds `target_dependent: true` run images (`oss-crs-runner:<crs>-<module>-<target_hash>`). | Provide builder Dockerfile(s) and compile scripts that call `libCRS submit-build-output` (or `skip-build-output`). |
| **3. Run** | `oss-crs run --compose-file <file> --fuzz-proj-path <path> --target-harness <name>` | Launches CRS run-phase module containers, shared infra, and builder/runner sidecars. Supports `--timeout`, `--seed-dir`, `--pov-dir`, `--diff`, `--report-dir`, and `--forward-artifacts`. | Run analysis/generation/execution modules; submit artifacts (`seed`, `pov`, `bug-candidate`, `report`) via `libCRS`. |

OSS-CRS also supports **source-only runs** (`--target-source-path` without `--fuzz-proj-path`), where the target source tree is bind-mounted read-only at `OSS_CRS_TARGET_SOURCE` with no build step — primarily used by `auditing` CRSs.

---

## 3. Exact CRS Interface Contract (`oss-crs/crs.yaml`)

Verified directly against `oss_crs/src/config/crs.py` (`CRSConfig` Pydantic schema):

- **Location:** Every CRS repository must place its manifest at `oss-crs/crs.yaml`.
- **Required fields:**
  - `name`: Unique CRS identifier (`[A-Za-z0-9][A-Za-z0-9_-]*`, max 128 chars).
  - `type`: Set of `CRSType` enum values:
    - `bug-finding`
    - `bug-fixing`
    - `bug-fixing-ensemble`
    - `bug-finding-triage`
    - `seed-filter`
    - `harness-gen`
    - `auditing`
  - `version`: Non-empty version string.
  - `crs_run_phase`: Mapping of module names to `CRSRunPhaseModule` (`dockerfile`, optional `target_dependent: bool = True`, optional `additional_env`).
  - `supported_target`: `mode` (`full`, `delta`), `language` (`c`, `c++`, `go`, `rust`, `python`, `jvm`, `swift`, `javascript`, `lua`), and optional `sanitizer` (`address`, `memory`, `undefined`), `architecture` (`x86_64`, `i386`), and `fuzzing_engine` (`libfuzzer`, `afl`, `honggfuzz`, `centipede`).
- **Optional fields:**
  - `docker_registry`: Registry URL (defaults to `""`).
  - `prepare_phase`: `{ hcl: "<path>.hcl" }`.
  - `target_build_phase`: List of `BuildConfig` (`name`, `dockerfile` or `oss-crs-infra:<module>`, `outputs`, `additional_env`).
  - `required_llms`: Minimum model dependency list validated against LiteLLM config before launch.
  - `required_inputs`: Validated subset of `{diff, pov, seed, bug-candidate, report, patch}`.
  - `required_envs`: Environment variable names validated before launch.

### Build Contexts & Arguments Provided by OSS-CRS

- `target_base_image`: Built OSS-Fuzz target image (source + build toolchain).
- `base_runner_image`: OS-matched OSS-Fuzz `base-runner` image (prevents `GLIBC` mismatches).
- `crs_version`: CRS version string from `crs.yaml`.
- `libcrs`: Additional Docker build context containing `libCRS` (installed via `/opt/libCRS/install.sh` or offline via `oss-crs-deps`).

---

## 4. Runtime Communication via `libCRS`

`libCRS` is pre-installed inside CRS containers (CLI `/usr/local/bin/libCRS` and Python package `libcrs`). It abstracts all host/cloud storage and networking behind environment variables injected at runtime:

| Environment Variable | Role |
|---|---|
| `OSS_CRS_NAME` / `OSS_CRS_SERVICE_NAME` | CRS identity and module DNS identity |
| `OSS_CRS_TARGET` / `OSS_CRS_TARGET_HARNESS` | Target project name and harness binary name |
| `OSS_CRS_BUILD_OUT_DIR` | Read-only build artifacts from `target_build_phase` |
| `OSS_CRS_SUBMIT_DIR` | Per-CRS write area for `pov`, `seed`, `bug-candidate`, `report`, `patch` |
| `OSS_CRS_FETCH_DIR` | Read-only inter-CRS exchange & bootup inputs |
| `OSS_CRS_SHARED_DIR` | Intra-CRS shared filesystem between modules |
| `OSS_CRS_LOG_DIR` | Host-persisted CRS logs (visible via `oss-crs artifacts`) |
| `OSS_CRS_TARGET_SOURCE` / `OSS_CRS_FUZZ_PROJ` | Read-only mounts of target source and OSS-Fuzz project |
| `OSS_CRS_LLM_API_URL` / `OSS_CRS_LLM_API_KEY_FILE` | LiteLLM proxy endpoint and per-CRS secret key file |

Key `libCRS` operations relevant to `crs-proxyguard`:

- `libCRS download-build-output <src> <dst>` — Retrieve compiled target/ASAN binaries during run phase.
- `libCRS download-source target-source <dst>` — Access NGINX source tree for attack-surface analysis.
- `libCRS register-submit-dir seed <dir>` — Background watchdog submitting generated HTTP/2 seed corpus with MD5 deduplication.
- `libCRS register-submit-dir pov <dir>` — Background watchdog submitting reproducible crash/anomaly inputs.
- `libCRS submit bug-candidate <file>` — Submit structured static/dynamic candidate findings.
- `libCRS submit report <dir>` — Bundle Markdown/JSON campaign and evaluation reports into a tarball.
- `libCRS register-log-dir <dir>` — Persist campaign logs to host artifacts.

---

## 5. NGINX Target Compatibility with OSS-CRS & OSS-Fuzz

OSS-CRS natively targets projects structured in the OSS-Fuzz format (`Dockerfile`, `build.sh`, optional `project.yaml`).

- **Existing OSS-Fuzz NGINX project (`google/oss-fuzz/projects/nginx`):**
  - Builds NGINX with ASAN/UBSAN and `libFuzzer`, patching `main()` via `wrappers.c` / `make_fuzzers` to expose `LLVMFuzzerTestOneInput` (e.g., `http_request_fuzzer.cc`, structured via `libprotobuf-mutator`).
- **Gap for reverse-proxy protocol research:**
  - In-process request harnesses exercise single-request parsing routines well, but reverse-proxy vulnerabilities in NGINX's HTTP/2 subsystem (`src/http/v2/`) frequently depend on **multi-frame sequences**, **connection preface + SETTINGS negotiation**, **stream state transitions**, **HPACK dynamic table state**, and **worker process lifecycle** (which occur over a live TCP/HTTP2 socket).
- **Dual-Mode Design for `crs-proxyguard`:**
  1. **Standalone Local Mode (Primary Prototype):** Runs `crs-proxyguard` directly via Python CLI against an isolated local Dockerized NGINX container (with optional ASAN-instrumented NGINX build) and local NGINX source tree. Requires no external LLM key and no modifications to upstream `oss-crs`.
  2. **OSS-CRS Container Mode (Planned Integration):** Packages `crs-proxyguard` with `oss-crs/crs.yaml`, `oss-crs/build.hcl`, and a `libCRS` adapter (`crs/integration/libcrs_adapter.py`) so it can be referenced via `local_path` in an `oss-crs` compose file as a `bug-finding` CRS (`supported_target: { mode: [full], language: [c], sanitizer: [address, undefined] }`), exporting generated seeds, reproducible PoVs, and campaign reports through `libCRS`.

---

## 6. Proposed `crs-proxyguard` Manifest (`oss-crs/crs.yaml` Draft)

The following manifest conforms to `oss_crs/src/config/crs.py` (`CRSConfig`) and will be implemented and validated in Phase 3+:

```yaml
name: crs-proxyguard
type:
  - bug-finding
version: "0.1.0"
docker_registry: "local"

prepare_phase:
  hcl: oss-crs/build.hcl

target_build_phase:
  - name: nginx-asan-build
    dockerfile: oss-crs/nginx-builder.Dockerfile
    outputs:
      - asan/build
      - asan/src
    additional_env:
      SANITIZER: address

crs_run_phase:
  proxyguard:
    dockerfile: oss-crs/proxyguard.Dockerfile
    target_dependent: false
    additional_env:
      PROXYGUARD_MODE: "oss-crs"

supported_target:
  mode:
    - full
  language:
    - c
  sanitizer:
    - address
    - undefined
  architecture:
    - x86_64
  fuzzing_engine:
    - libfuzzer
    - afl
```

Note that `required_llms` is intentionally omitted so `crs-proxyguard` can run under `llm_config: null` (deterministic mode without an API key) and opportunistically use `OSS_CRS_LLM_API_URL` / `OSS_CRS_LLM_API_KEY_FILE` when configured.

---

## 7. Integration Boundaries & Current Status (Updated in Phase 4)

- **Upstream `oss-crs` untouched:** `crs-proxyguard` lives in its own repository and consumes only documented `oss-crs` interfaces (`crs.yaml`, `build.hcl`, `compose.local.yaml`, `libCRS`, and `OSS_CRS_*` environment variables).
- **What is implemented & verified:**
  - `oss-crs/crs.yaml` validated directly against upstream `oss_crs.src.config.crs.CRSConfig.from_yaml_file` (**PASS**).
  - `oss-crs/compose.local.yaml` validated directly against upstream `oss_crs.src.config.crs_compose.CRSComposeConfig.from_yaml_file` (**PASS**).
  - `oss-crs/build.hcl`, `oss-crs/nginx-builder.Dockerfile`, and `oss-crs/proxyguard.Dockerfile` created according to upstream build-arg contracts (`target_base_image`, `crs_version`, `libcrs`).
  - `crs/integration/libcrs_adapter.py` implements `submit`, `fetch`, `download_build_output`, `download_source`, `register_log_dir`, and `read_llm_api_key` with standalone no-op fallback, covered by unit tests.
- **What is not yet tested end-to-end:**
  - Executing `uv run oss-crs prepare`, `oss-crs build-target`, and `oss-crs run` against an `oss-fuzz/projects/nginx` checkout has **not yet been executed** end-to-end (live standalone Docker NGINX execution and `Dockerfile.demo` container execution have been verified locally on Docker 28.5.2).
