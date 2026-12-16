"""End-to-end HTTP/2 validation, evidence generation, and replay tests."""

from __future__ import annotations

import json
import socket
import struct
import threading
from pathlib import Path

from crs.cli import main
from crs.core.models import (
    CampaignConfig,
    DetectionClassification,
    TargetConfig,
)
from crs.core.orchestrator import CampaignOrchestrator
from crs.executor.runner import HTTP2_CLIENT_PREFACE, build_http2_frame, parse_http2_frames
from crs.generator.hpack import HPACKDecodeError, decode_hpack_block


def _evaluate_h2_request_bytes(data: bytes) -> bytes:
    """RFC 9113 subset protocol validator used as an isolated local loopback test fixture."""
    settings_server = build_http2_frame(0x4, 0x0, 0, b"")
    if not data.startswith(HTTP2_CLIENT_PREFACE):
        return settings_server + build_http2_frame(0x7, 0x0, 0, struct.pack("!II", 0, 1))

    frames = parse_http2_frames(data[len(HTTP2_CLIENT_PREFACE) :])
    responses = [settings_server]
    open_streams: set[int] = set()
    expecting_continuation_stream: int | None = None

    def goaway(err_code: int) -> bytes:
        return b"".join(responses) + build_http2_frame(
            0x7, 0x0, 0, struct.pack("!II", 0, err_code)
        )

    offset = len(HTTP2_CLIENT_PREFACE)
    for f in frames:
        ftype = f["type_code"]
        flags = f["flags"]
        sid = f["stream_id"]
        length = f["length"]
        payload = data[offset + 9 : offset + 9 + length]
        offset += 9 + length

        if expecting_continuation_stream is not None:
            if ftype != 0x9 or sid != expecting_continuation_stream:
                return goaway(1)  # PROTOCOL_ERROR
            if flags & 0x4:
                expecting_continuation_stream = None
            continue

        if ftype == 0x4:  # SETTINGS
            if sid != 0:
                return goaway(1)  # PROTOCOL_ERROR
            if (flags & 0x1) and length != 0:
                return goaway(6)  # FRAME_SIZE_ERROR
            if length % 6 != 0:
                return goaway(6)  # FRAME_SIZE_ERROR
            if not (flags & 0x1):
                responses.append(build_http2_frame(0x4, 0x1, 0, b""))
        elif ftype == 0x6:  # PING
            if sid != 0:
                return goaway(1)
            if length != 8:
                return goaway(6)
            responses.append(build_http2_frame(0x6, 0x1, 0, payload))
        elif ftype == 0x1:  # HEADERS
            if sid == 0 or sid % 2 == 0:
                return goaway(1)
            try:
                hdrs = decode_hpack_block(payload)
            except HPACKDecodeError:
                return goaway(9)  # COMPRESSION_ERROR
            seen_pseudo: set[str] = set()
            for k, _ in hdrs:
                if any(c.isupper() for c in k):
                    return goaway(1)
                if k.startswith(":"):
                    if k in seen_pseudo:
                        return goaway(1)
                    seen_pseudo.add(k)
            open_streams.add(sid)
            if not (flags & 0x4):
                expecting_continuation_stream = sid
            else:
                responses.append(build_http2_frame(0x1, 0x4 | 0x1, sid, b"\x88"))
        elif ftype == 0x0:  # DATA
            if sid == 0 or sid not in open_streams:
                return goaway(1)
            if flags & 0x8:
                if length == 0 or payload[0] >= length:
                    return goaway(1)
        elif ftype == 0x8:  # WINDOW_UPDATE
            if length != 4:
                return goaway(6)
            inc = struct.unpack("!I", payload)[0] & 0x7FFFFFFF
            if inc == 0:
                return goaway(1)
            if 65535 + inc > 0x7FFFFFFF:
                return goaway(3)  # FLOW_CONTROL_ERROR
        elif ftype == 0x2:  # PRIORITY
            if length != 5:
                return goaway(6)
            dep = struct.unpack("!I", payload[:4])[0] & 0x7FFFFFFF
            if dep == sid:
                return goaway(1)
        elif ftype == 0x3:  # RST_STREAM
            if sid == 0 or sid not in open_streams:
                return goaway(1)
        else:
            # RFC 9113 Sec 4.1: ignore unknown frame types
            continue

    return b"".join(responses)


def _start_rfc9113_validator_server() -> tuple[int, socket.socket]:
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(32)
    port = srv.getsockname()[1]

    def _serve() -> None:
        srv.settimeout(10.0)
        try:
            while True:
                try:
                    conn, _ = srv.accept()
                except OSError:
                    break
                with conn:
                    conn.settimeout(1.0)
                    try:
                        req = conn.recv(65535)
                    except OSError:
                        req = b""
                    if req:
                        conn.sendall(_evaluate_h2_request_bytes(req))
        finally:
            srv.close()

    threading.Thread(target=_serve, daemon=True).start()
    return port, srv


def test_end_to_end_campaign_evidence_and_replay(tmp_path: Path) -> None:
    src_dir = tmp_path / "nginx-src" / "src" / "http" / "v2"
    src_dir.mkdir(parents=True)
    (src_dir / "ngx_http_v2.c").write_text(
        "static u_char *\nngx_http_v2_state_head(void *h2c)\n{\n"
        "  h2c->state.handler = ngx_http_v2_state_headers;\n"
        "  return NGX_HTTP_V2_HEADERS_FRAME;\n}\n",
        encoding="utf-8",
    )

    port, srv = _start_rfc9113_validator_server()
    try:
        cfg = CampaignConfig(
            campaign_name="e2e-phase4-validation",
            seed=42,
            output_dir=str(tmp_path / "reports"),
            mode="standalone",
            source_dir=str(tmp_path / "nginx-src"),
            target=TargetConfig(
                name="local-h2-validator-fixture",
                nginx_version="rfc9113-test-fixture",
                host="127.0.0.1",
                http2_port=port,
                health_port=port,
                manage_container=False,
            ),
        )
        report = CampaignOrchestrator(cfg).run_campaign()

        assert report.total_executed == 22
        assert report.classification_counts.get(DetectionClassification.CONFIRMED_VULNERABILITY.value, 0) == 0
        assert report.classification_counts[DetectionClassification.CLEAN_PASS.value] == 4
        assert report.classification_counts[DetectionClassification.EXPECTED_PROTOCOL_ANOMALY.value] == 18
        assert report.attack_surface_summary is not None
        assert report.attack_surface_summary["functions_count"] >= 1

        report_dir = tmp_path / "reports" / report.campaign_id
        for filename in (
            "campaign_report.json",
            "campaign_report.md",
            "evidence.json",
            "evidence.md",
            "attack_surface.json",
        ):
            assert (report_dir / filename).is_file()

        evidence_data = json.loads((report_dir / "evidence.json").read_text(encoding="utf-8"))
        assert len(evidence_data["records"]) == 22

        # Verify deterministic CLI replay of a saved corpus case
        rc = main(
            [
                "replay",
                "--corpus",
                str(report_dir / "corpus"),
                "--test-id",
                "h2-hpack-001",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ]
        )
        assert rc == 0
    finally:
        srv.close()
