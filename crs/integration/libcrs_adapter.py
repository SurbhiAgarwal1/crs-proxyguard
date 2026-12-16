"""Adapter for OpenSSF OSS-CRS runtime environment and libCRS CLI.

All environment variable names, artifact types, and crs.yaml schema fields are
verified against upstream `ossf/oss-crs` (`oss_crs/src/config/crs.py` and
`docs/design/libCRS.md`).
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

import yaml

logger = logging.getLogger(__name__)

VALID_CRS_TYPES = frozenset(
    {
        "bug-finding",
        "bug-fixing",
        "bug-fixing-ensemble",
        "bug-finding-triage",
        "seed-filter",
        "harness-gen",
        "auditing",
    }
)
VALID_SUBMIT_TYPES = frozenset({"pov", "seed", "bug-candidate", "report", "patch"})
VALID_FETCH_TYPES = frozenset({"pov", "seed", "bug-candidate", "report", "patch", "diff"})
VALID_TARGET_MODES = frozenset({"full", "delta"})
VALID_TARGET_LANGUAGES = frozenset(
    {"c", "c++", "go", "rust", "python", "jvm", "swift", "javascript", "lua"}
)


@dataclass(frozen=True)
class OSSCRSEnvironment:
    """Snapshot of OSS-CRS framework-injected environment variables."""

    run_env_type: Optional[str]
    crs_name: Optional[str]
    service_name: Optional[str]
    target: Optional[str]
    target_harness: Optional[str]
    build_out_dir: Optional[str]
    submit_dir: Optional[str]
    fetch_dir: Optional[str]
    shared_dir: Optional[str]
    log_dir: Optional[str]
    target_source: Optional[str]
    fuzz_proj: Optional[str]
    llm_api_url: Optional[str]
    llm_api_key_file: Optional[str]

    @property
    def is_oss_crs_runtime(self) -> bool:
        """Return True when running inside an OSS-CRS orchestrated container."""
        return bool(self.crs_name and self.submit_dir)

    @classmethod
    def from_environ(cls, env: Optional[Mapping[str, str]] = None) -> "OSSCRSEnvironment":
        e = env if env is not None else os.environ
        return cls(
            run_env_type=e.get("OSS_CRS_RUN_ENV_TYPE"),
            crs_name=e.get("OSS_CRS_NAME"),
            service_name=e.get("OSS_CRS_SERVICE_NAME"),
            target=e.get("OSS_CRS_TARGET"),
            target_harness=e.get("OSS_CRS_TARGET_HARNESS"),
            build_out_dir=e.get("OSS_CRS_BUILD_OUT_DIR"),
            submit_dir=e.get("OSS_CRS_SUBMIT_DIR"),
            fetch_dir=e.get("OSS_CRS_FETCH_DIR"),
            shared_dir=e.get("OSS_CRS_SHARED_DIR"),
            log_dir=e.get("OSS_CRS_LOG_DIR"),
            target_source=e.get("OSS_CRS_TARGET_SOURCE"),
            fuzz_proj=e.get("OSS_CRS_FUZZ_PROJ"),
            llm_api_url=e.get("OSS_CRS_LLM_API_URL"),
            llm_api_key_file=e.get("OSS_CRS_LLM_API_KEY_FILE"),
        )


class LibCRSAdapter:
    """Thin wrapper around the `libCRS` CLI with safe standalone no-op fallback."""

    def __init__(
        self,
        env: Optional[OSSCRSEnvironment] = None,
        libcrs_bin: Optional[str] = None,
    ) -> None:
        self.env = env if env is not None else OSSCRSEnvironment.from_environ()
        self.libcrs_bin = libcrs_bin if libcrs_bin is not None else shutil.which("libCRS")

    @property
    def is_active(self) -> bool:
        """True only when both OSS-CRS env vars and the libCRS binary are present."""
        return self.env.is_oss_crs_runtime and self.libcrs_bin is not None

    def _run_libcrs(self, args: list[str], timeout: float = 60.0) -> Optional[subprocess.CompletedProcess[str]]:
        if not self.is_active:
            logger.debug("Standalone mode: skipping libCRS %s", " ".join(args))
            return None
        assert self.libcrs_bin is not None
        return subprocess.run(
            [self.libcrs_bin, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    def submit(self, artifact_type: str, file_path: Path) -> bool:
        """Submit an artifact via `libCRS submit <type> <path>`."""
        if artifact_type not in VALID_SUBMIT_TYPES:
            raise ValueError(
                f"Invalid libCRS submit type {artifact_type!r}; "
                f"expected one of {sorted(VALID_SUBMIT_TYPES)}"
            )
        if not file_path.exists():
            raise FileNotFoundError(f"Artifact path does not exist: {file_path}")

        proc = self._run_libcrs(["submit", artifact_type, str(file_path)])
        if proc is None:
            return False
        if proc.returncode != 0:
            logger.warning("libCRS submit failed (%d): %s", proc.returncode, proc.stderr.strip())
            return False
        return True

    def fetch(self, artifact_type: str, dst_dir: Path) -> list[str]:
        """Fetch shared artifacts via `libCRS fetch <type> <dst_dir>`."""
        if artifact_type not in VALID_FETCH_TYPES:
            raise ValueError(
                f"Invalid libCRS fetch type {artifact_type!r}; "
                f"expected one of {sorted(VALID_FETCH_TYPES)}"
            )
        if not self.is_active:
            return []

        dst_dir.mkdir(parents=True, exist_ok=True)
        proc = self._run_libcrs(["fetch", artifact_type, str(dst_dir)])
        if proc is None or proc.returncode != 0:
            return []
        return [line.strip() for line in proc.stdout.splitlines() if line.strip()]

    def download_build_output(self, src_path: str, dst_path: Path) -> bool:
        """Retrieve a build artifact via `libCRS download-build-output <src> <dst>`."""
        proc = self._run_libcrs(["download-build-output", src_path, str(dst_path)])
        return proc is not None and proc.returncode == 0

    def download_source(self, source_type: str, dst_path: Path) -> bool:
        """Download source tree via `libCRS download-source <fuzz-proj|target-source> <dst>`."""
        if source_type not in {"fuzz-proj", "target-source"}:
            raise ValueError(f"Invalid source_type: {source_type!r}")
        proc = self._run_libcrs(["download-source", source_type, str(dst_path)])
        return proc is not None and proc.returncode == 0

    def register_log_dir(self, local_dir: Path) -> bool:
        """Persist a local log directory via `libCRS register-log-dir <path>`."""
        proc = self._run_libcrs(["register-log-dir", str(local_dir)])
        return proc is not None and proc.returncode == 0

    def read_llm_api_key(self) -> Optional[str]:
        """Read per-CRS LiteLLM API key from `OSS_CRS_LLM_API_KEY_FILE` if configured."""
        if not self.env.llm_api_key_file:
            return None
        key_path = Path(self.env.llm_api_key_file)
        if not key_path.is_file():
            return None
        key = key_path.read_text(encoding="utf-8").strip()
        return key or None


def validate_crs_yaml(crs_yaml_path: Path) -> list[str]:
    """Validate an `oss-crs/crs.yaml` file against upstream `CRSConfig` rules.

    Returns a list of validation error messages (empty list means valid).
    """
    errors: list[str] = []
    if not crs_yaml_path.is_file():
        return [f"File not found: {crs_yaml_path}"]

    data = yaml.safe_load(crs_yaml_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return ["crs.yaml root must be a YAML mapping"]

    for req in ("name", "type", "version", "crs_run_phase", "supported_target"):
        if req not in data or not data[req]:
            errors.append(f"Missing required field: {req}")

    crs_types = data.get("type")
    if isinstance(crs_types, list):
        unknown = set(crs_types) - VALID_CRS_TYPES
        if unknown:
            errors.append(f"Unknown CRSType values: {sorted(unknown)}")
    elif crs_types is not None:
        errors.append("Field 'type' must be a list of CRSType values")

    prepare = data.get("prepare_phase")
    if isinstance(prepare, dict):
        hcl = prepare.get("hcl", "")
        if not isinstance(hcl, str) or not hcl.endswith(".hcl"):
            errors.append("prepare_phase.hcl must end with '.hcl'")

    run_phase = data.get("crs_run_phase")
    if isinstance(run_phase, dict):
        for mod_name, mod_cfg in run_phase.items():
            if not isinstance(mod_cfg, dict) or not mod_cfg.get("dockerfile"):
                errors.append(f"crs_run_phase.{mod_name} must define 'dockerfile'")
            else:
                df = str(mod_cfg["dockerfile"])
                if not (
                    df.startswith("oss-crs-infra:")
                    or df.endswith(".Dockerfile")
                    or "Dockerfile" in df
                ):
                    errors.append(f"Invalid dockerfile path in crs_run_phase.{mod_name}: {df}")

    supported = data.get("supported_target")
    if isinstance(supported, dict):
        modes = supported.get("mode", [])
        langs = supported.get("language", [])
        if not modes or set(modes) - VALID_TARGET_MODES:
            errors.append(f"Invalid supported_target.mode: {modes}")
        if not langs or set(langs) - VALID_TARGET_LANGUAGES:
            errors.append(f"Invalid supported_target.language: {langs}")

    return errors
