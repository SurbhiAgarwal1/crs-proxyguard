"""Tests for TcpFrameRunner and CampaignOrchestrator using a local loopback server."""

from __future__ import annotations

import json
import socket
import struct
import threading
from pathlib import Path

from crs.core.models import (
    CampaignConfig,
    ExecutionOutcome,
    TargetConfig,
    TestCase,
)
from crs.core.orchestrator import CampaignOrchestrator, build_phase3_baseline_cases
from crs.executor.runner import (
    HTTP2_CLIENT_PREFACE,
    TcpFrameRunner,
    build_http2_frame,
    parse_http2_frames,
)


def _start_local_h2_stub(response_bytes: bytes) -> tuple[int, threading.Thread, socket.socket]:
    """Start a minimal local TCP server on an ephemeral loopback port."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(5)
    port = srv.getsockname()[1]

    def _serve() -> None:
        srv.settimeout(5.0)
        try:
            while True:
                try:
                    conn, _ = srv.accept()
                except OSError:
                    break
                with conn:
                    conn.settimeout(1.0)
                    try:
                        conn.recv(4096)
                    except OSError:
                        pass
                    conn.sendall(response_bytes)
        finally:
            srv.close()

    t = threading.Thread(target=_serve, daemon=True)
    t.start()
    return port, t, srv


def test_parse_http2_frames_settings_and_goaway() -> None:
    settings = build_http2_frame(0x4, 0x0, 0, b"")
    goaway_payload = struct.pack("!II", 0, 1)  # last_stream_id=0, PROTOCOL_ERROR=1
    goaway = build_http2_frame(0x7, 0x0, 0, goaway_payload)

    parsed = parse_http2_frames(settings + goaway)
    assert len(parsed) == 2
    assert parsed[0]["type"] == "SETTINGS"
    assert parsed[1]["type"] == "GOAWAY"
    assert parsed[1]["error_code"] == 1


def test_runner_classifies_goaway_protocol_error() -> None:
    goaway_payload = struct.pack("!II", 0, 1)
    goaway = build_http2_frame(0x7, 0x0, 0, goaway_payload)
    port, _, srv = _start_local_h2_stub(goaway)
    try:
        runner = TcpFrameRunner(host="127.0.0.1", port=port, timeout_seconds=2.0)
        tc = build_phase3_baseline_cases()[2]
        result = runner.execute(tc, health_check_fn=lambda: True)
        assert result.outcome == ExecutionOutcome.PROTOCOL_ERROR
        assert result.target_healthy_after is True
        assert result.http2_frames_received[0]["type"] == "GOAWAY"
    finally:
        srv.close()


def test_runner_classifies_unhealthy_target_as_abnormal_exit() -> None:
    settings = build_http2_frame(0x4, 0x0, 0, b"")
    port, _, srv = _start_local_h2_stub(settings)
    try:
        runner = TcpFrameRunner(host="127.0.0.1", port=port, timeout_seconds=2.0)
        tc = build_phase3_baseline_cases()[0]
        result = runner.execute(tc, health_check_fn=lambda: False)
        assert result.outcome == ExecutionOutcome.ABNORMAL_EXIT
        assert result.target_healthy_after is False
    finally:
        srv.close()


def test_orchestrator_runs_campaign_and_writes_reports(tmp_path: Path) -> None:
    settings = build_http2_frame(0x4, 0x0, 0, b"")
    port, _, srv = _start_local_h2_stub(settings)
    try:
        cfg = CampaignConfig(
            campaign_name="unit-test-campaign",
            output_dir=str(tmp_path),
            mode="standalone",
            target=TargetConfig(
                host="127.0.0.1",
                http2_port=port,
                health_port=port,
                manage_container=False,
            ),
        )
        orchestrator = CampaignOrchestrator(cfg)
        cases = [
            TestCase(
                test_id="tc-001",
                name="settings_handshake",
                description="Minimal HTTP/2 preface + SETTINGS",
                payload_hex=(HTTP2_CLIENT_PREFACE + settings).hex(),
            )
        ]
        report = orchestrator.run_campaign(test_cases=cases)

        assert report.total_executed == 1
        assert report.outcome_counts == {"pass": 1}

        report_dir = tmp_path / report.campaign_id
        json_file = report_dir / "campaign_report.json"
        md_file = report_dir / "campaign_report.md"
        assert json_file.is_file()
        assert md_file.is_file()

        loaded = json.loads(json_file.read_text(encoding="utf-8"))
        assert loaded["campaign_name"] == "unit-test-campaign"
        assert loaded["total_executed"] == 1
        assert "tc-001" in md_file.read_text(encoding="utf-8")
    finally:
        srv.close()
