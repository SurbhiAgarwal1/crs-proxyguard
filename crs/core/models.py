"""Structured Pydantic models for crs-proxyguard campaigns, execution, and evidence."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class ExecutionOutcome(str, Enum):
    """Explicit classification of a single test execution outcome."""

    PASS = "pass"
    PROTOCOL_ERROR = "protocol_error"
    CONNECTION_ERROR = "connection_error"
    TIMEOUT = "timeout"
    ABNORMAL_EXIT = "abnormal_exit"
    CRASH = "crash"


class DetectionClassification(str, Enum):
    """Evidence-level security classification for every executed test case.

    Explicitly separates verified security findings from expected RFC 9113
    protocol rejections, failed runs, and inconclusive results.
    """

    CONFIRMED_VULNERABILITY = "confirmed_vulnerability"
    EXPECTED_PROTOCOL_ANOMALY = "expected_protocol_anomaly"
    CLEAN_PASS = "clean_pass"
    FAILED_TEST = "failed_test"
    INCONCLUSIVE = "inconclusive"


class TargetConfig(BaseModel):
    """Configuration for the isolated local NGINX target."""

    name: str = "nginx"
    nginx_version: str = "1.27-alpine"
    image_name: str = "crs-proxyguard-nginx:1.27-alpine"
    container_name: str = "crs-proxyguard-nginx-target"
    host: str = "127.0.0.1"
    http2_port: int = Field(default=18080, ge=1, le=65535)
    health_port: int = Field(default=18081, ge=1, le=65535)
    startup_timeout_seconds: float = Field(default=15.0, gt=0)
    request_timeout_seconds: float = Field(default=3.0, gt=0)
    manage_container: bool = True

    @field_validator("host")
    @classmethod
    def validate_local_host(cls, v: str) -> str:
        """Restrict target host to loopback addresses for responsible local testing."""
        allowed = {"127.0.0.1", "localhost", "::1"}
        if v not in allowed:
            raise ValueError(
                f"Target host must be a local loopback address ({sorted(allowed)}), got: {v!r}"
            )
        return v


class LLMConfig(BaseModel):
    """Optional LLM reasoning configuration. Disabled by default."""

    enabled: bool = False
    provider: Optional[str] = None
    model: Optional[str] = None


class CampaignConfig(BaseModel):
    """Top-level configuration for a crs-proxyguard testing campaign."""

    campaign_name: str = "proxyguard-campaign"
    seed: int = 42
    output_dir: str = "reports"
    mode: Literal["standalone", "oss-crs"] = "standalone"
    source_dir: Optional[str] = None
    target: TargetConfig = Field(default_factory=TargetConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)


class TargetMetadata(BaseModel):
    """Observed build, runtime, and configuration metadata for the NGINX target."""

    target_name: str
    nginx_version: str
    image_name: str
    container_name: str
    container_id: Optional[str] = None
    host: str
    http2_port: int
    health_port: int
    healthy: bool = False
    config_snippet: Optional[str] = None
    worker_pids: list[int] = Field(default_factory=list)


class TestCase(BaseModel):
    """A deterministic, replayable protocol test case."""

    __test__ = False

    test_id: str
    name: str
    description: str
    category: str = "http2-baseline"
    payload_hex: str
    expected_behavior: str = "Valid HTTP/2 server response or clean protocol error"

    @property
    def payload_bytes(self) -> bytes:
        return bytes.fromhex(self.payload_hex)


class ExecutionResult(BaseModel):
    """Recorded result of executing a single TestCase against the target."""

    test_id: str
    test_name: str
    outcome: ExecutionOutcome
    duration_ms: float
    bytes_sent: int
    bytes_received: int
    response_preview_hex: str = ""
    http2_frames_received: list[dict[str, Any]] = Field(default_factory=list)
    error_message: Optional[str] = None
    target_healthy_after: Optional[bool] = None
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class EvidenceRecord(BaseModel):
    """Structured evidence record for a single executed test case."""

    test_id: str
    test_name: str
    category: str
    objective: str
    expected_behavior: str
    target_endpoint: str
    target_version: str
    input_payload_file: str
    input_bytes_sent: int
    execution_outcome: ExecutionOutcome
    detection_classification: DetectionClassification
    duration_ms: float
    bytes_received: int
    http2_frames_received: list[dict[str, Any]] = Field(default_factory=list)
    error_message: Optional[str] = None
    target_healthy_after: Optional[bool] = None
    target_logs_excerpt: str = ""
    reproduction_command: str
    timestamp: str


class CampaignReport(BaseModel):
    """Structured report emitted at the end of a campaign."""

    campaign_id: str
    campaign_name: str
    mode: str
    seed: int
    started_at: str
    finished_at: str
    target_metadata: TargetMetadata
    total_executed: int
    outcome_counts: dict[str, int]
    classification_counts: dict[str, int] = Field(default_factory=dict)
    attack_surface_summary: Optional[dict[str, Any]] = None
    results: list[ExecutionResult]
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
