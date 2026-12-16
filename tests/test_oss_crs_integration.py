"""Tests for OSS-CRS manifest validation, environment parsing, and libCRS adapter."""

from pathlib import Path

import pytest

from crs.cli import main
from crs.integration.libcrs_adapter import (
    LibCRSAdapter,
    OSSCRSEnvironment,
    validate_crs_yaml,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_project_crs_yaml_is_valid() -> None:
    crs_yaml = PROJECT_ROOT / "oss-crs" / "crs.yaml"
    errors = validate_crs_yaml(crs_yaml)
    assert errors == []


def test_cli_validate_crs_yaml_succeeds() -> None:
    rc = main(["validate-crs-yaml", "--file", str(PROJECT_ROOT / "oss-crs" / "crs.yaml")])
    assert rc == 0


def test_oss_crs_environment_detection() -> None:
    standalone_env = OSSCRSEnvironment.from_environ({})
    assert standalone_env.is_oss_crs_runtime is False

    oss_crs_env = OSSCRSEnvironment.from_environ(
        {
            "OSS_CRS_RUN_ENV_TYPE": "local",
            "OSS_CRS_NAME": "crs-proxyguard",
            "OSS_CRS_TARGET": "nginx",
            "OSS_CRS_SUBMIT_DIR": "/OSS_CRS_SUBMIT_DIR",
            "OSS_CRS_FETCH_DIR": "/OSS_CRS_FETCH_DIR",
        }
    )
    assert oss_crs_env.is_oss_crs_runtime is True
    assert oss_crs_env.target == "nginx"


def test_libcrs_adapter_standalone_noop(tmp_path: Path) -> None:
    sample_file = tmp_path / "seed.bin"
    sample_file.write_bytes(b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n")

    adapter = LibCRSAdapter(env=OSSCRSEnvironment.from_environ({}), libcrs_bin=None)
    assert adapter.is_active is False
    assert adapter.submit("seed", sample_file) is False
    assert adapter.fetch("seed", tmp_path / "fetched") == []


def test_libcrs_adapter_rejects_invalid_artifact_type(tmp_path: Path) -> None:
    sample_file = tmp_path / "seed.bin"
    sample_file.write_bytes(b"test")

    adapter = LibCRSAdapter(env=OSSCRSEnvironment.from_environ({}), libcrs_bin=None)
    with pytest.raises(ValueError, match="Invalid libCRS submit type"):
        adapter.submit("not-a-valid-type", sample_file)


def test_libcrs_reads_llm_api_key_file(tmp_path: Path) -> None:
    key_file = tmp_path / "llm_key"
    key_file.write_text("sk-test-placeholder\n", encoding="utf-8")

    env = OSSCRSEnvironment.from_environ({"OSS_CRS_LLM_API_KEY_FILE": str(key_file)})
    adapter = LibCRSAdapter(env=env, libcrs_bin=None)
    assert adapter.read_llm_api_key() == "sk-test-placeholder"
