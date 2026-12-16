"""Configuration loader supporting YAML files and environment variable overrides."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping, Optional

import yaml

from crs.core.models import CampaignConfig


def load_config(
    config_path: Optional[str | Path] = None,
    env: Optional[Mapping[str, str]] = None,
) -> CampaignConfig:
    """Load CampaignConfig from YAML (if provided) and apply environment overrides.

    Supported environment variables:
      - PROXYGUARD_MODE: "standalone" or "oss-crs"
      - PROXYGUARD_CAMPAIGN_NAME: campaign identifier
      - PROXYGUARD_OUTPUT_DIR: report output directory
      - PROXYGUARD_SEED: integer random seed
      - PROXYGUARD_NGINX_VERSION: NGINX image tag
      - PROXYGUARD_HTTP2_PORT: local HTTP/2 port
      - PROXYGUARD_HEALTH_PORT: local health port
      - PROXYGUARD_MANAGE_CONTAINER: "true"/"false"
    """
    environ = env if env is not None else os.environ
    raw: dict = {}

    if config_path is not None:
        path = Path(config_path)
        if not path.is_file():
            raise FileNotFoundError(f"Configuration file not found: {path}")
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
        if loaded is not None:
            if not isinstance(loaded, dict):
                raise ValueError("Configuration YAML root must be a mapping")
            raw = loaded

    if "PROXYGUARD_MODE" in environ:
        raw["mode"] = environ["PROXYGUARD_MODE"].strip()
    elif "OSS_CRS_NAME" in environ and "mode" not in raw:
        raw["mode"] = "oss-crs"

    if "PROXYGUARD_CAMPAIGN_NAME" in environ:
        raw["campaign_name"] = environ["PROXYGUARD_CAMPAIGN_NAME"].strip()
    if "PROXYGUARD_OUTPUT_DIR" in environ:
        raw["output_dir"] = environ["PROXYGUARD_OUTPUT_DIR"].strip()
    if "PROXYGUARD_SEED" in environ:
        raw["seed"] = int(environ["PROXYGUARD_SEED"])

    target = dict(raw.get("target") or {})
    if "PROXYGUARD_NGINX_VERSION" in environ:
        version = environ["PROXYGUARD_NGINX_VERSION"].strip()
        target["nginx_version"] = version
        target["image_name"] = f"crs-proxyguard-nginx:{version}"
    if "PROXYGUARD_HTTP2_PORT" in environ:
        target["http2_port"] = int(environ["PROXYGUARD_HTTP2_PORT"])
    if "PROXYGUARD_HEALTH_PORT" in environ:
        target["health_port"] = int(environ["PROXYGUARD_HEALTH_PORT"])
    if "PROXYGUARD_MANAGE_CONTAINER" in environ:
        target["manage_container"] = (
            environ["PROXYGUARD_MANAGE_CONTAINER"].strip().lower() in {"1", "true", "yes"}
        )

    if target:
        raw["target"] = target

    return CampaignConfig.model_validate(raw)
