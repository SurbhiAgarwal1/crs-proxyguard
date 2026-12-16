"""Tests for configuration loading, validation, and environment overrides."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from crs.core.config import load_config
from crs.core.models import TargetConfig

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_load_default_yaml() -> None:
    cfg = load_config(PROJECT_ROOT / "configs" / "default.yaml", env={})
    assert cfg.campaign_name == "proxyguard-phase3-smoke"
    assert cfg.mode == "standalone"
    assert cfg.seed == 42
    assert cfg.target.host == "127.0.0.1"
    assert cfg.target.http2_port == 18080
    assert cfg.llm.enabled is False


def test_env_overrides() -> None:
    cfg = load_config(
        PROJECT_ROOT / "configs" / "default.yaml",
        env={
            "PROXYGUARD_MODE": "oss-crs",
            "PROXYGUARD_SEED": "99",
            "PROXYGUARD_NGINX_VERSION": "1.26-alpine",
            "PROXYGUARD_HTTP2_PORT": "19080",
            "PROXYGUARD_MANAGE_CONTAINER": "false",
        },
    )
    assert cfg.mode == "oss-crs"
    assert cfg.seed == 99
    assert cfg.target.nginx_version == "1.26-alpine"
    assert cfg.target.image_name == "crs-proxyguard-nginx:1.26-alpine"
    assert cfg.target.http2_port == 19080
    assert cfg.target.manage_container is False


def test_non_loopback_host_rejected() -> None:
    with pytest.raises(ValidationError, match="loopback"):
        TargetConfig(host="8.8.8.8")


def test_missing_config_file_raises() -> None:
    with pytest.raises(FileNotFoundError):
        load_config(PROJECT_ROOT / "configs" / "does-not-exist.yaml")
