"""Minimal TCP / HTTP/2 binary frame runner with deterministic replay."""

from __future__ import annotations

import socket
import struct
import time
from typing import Any, Callable, Optional

from crs.core.models import ExecutionOutcome, ExecutionResult, TestCase

# RFC 9113 Section 3.4 HTTP/2 client connection preface
HTTP2_CLIENT_PREFACE = b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"

HTTP2_FRAME_TYPES: dict[int, str] = {
    0x0: "DATA",
    0x1: "HEADERS",
    0x2: "PRIORITY",
    0x3: "RST_STREAM",
    0x4: "SETTINGS",
    0x5: "PUSH_PROMISE",
    0x6: "PING",
    0x7: "GOAWAY",
    0x8: "WINDOW_UPDATE",
    0x9: "CONTINUATION",
}


def build_http2_frame(
    frame_type: int,
    flags: int,
    stream_id: int,
    payload: bytes = b"",
) -> bytes:
    """Serialize a single 9-byte HTTP/2 frame header + payload (RFC 9113)."""
    length = len(payload)
    if length >= (1 << 24):
        raise ValueError(f"HTTP/2 frame payload too large: {length}")
    header = (
        length.to_bytes(3, "big")
        + struct.pack("!BBI", frame_type & 0xFF, flags & 0xFF, stream_id & 0x7FFFFFFF)
    )
    return header + payload


def parse_http2_frames(data: bytes) -> list[dict[str, Any]]:
    """Parse zero or more complete HTTP/2 frames from a raw response byte buffer."""
    frames: list[dict[str, Any]] = []
    offset = 0
    total = len(data)
    while offset + 9 <= total:
        length = int.from_bytes(data[offset : offset + 3], "big")
        frame_type = data[offset + 3]
        flags = data[offset + 4]
        stream_id = struct.unpack("!I", data[offset + 5 : offset + 9])[0] & 0x7FFFFFFF
        payload_start = offset + 9
        payload_end = payload_start + length
        if payload_end > total:
            break
        payload = data[payload_start:payload_end]
        frame_info: dict[str, Any] = {
            "type_code": frame_type,
            "type": HTTP2_FRAME_TYPES.get(frame_type, f"UNKNOWN(0x{frame_type:02x})"),
            "flags": flags,
            "stream_id": stream_id,
            "length": length,
        }
        if frame_type == 0x7 and len(payload) >= 8:
            last_stream, err_code = struct.unpack("!II", payload[:8])
            frame_info["last_stream_id"] = last_stream & 0x7FFFFFFF
            frame_info["error_code"] = err_code
        elif frame_type == 0x3 and len(payload) >= 4:
            (err_code,) = struct.unpack("!I", payload[:4])
            frame_info["error_code"] = err_code
        frames.append(frame_info)
        offset = payload_end
    return frames


class TcpFrameRunner:
    """Executes raw protocol test cases against a local TCP endpoint."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 18080,
        timeout_seconds: float = 3.0,
    ) -> None:
        self.host = host
        self.port = port
        self.timeout_seconds = timeout_seconds

    def execute(
        self,
        test_case: TestCase,
        health_check_fn: Optional[Callable[[], bool]] = None,
    ) -> ExecutionResult:
        """Send test_case payload to local host:port and classify the observed outcome."""
        payload = test_case.payload_bytes
        start = time.perf_counter()
        response_chunks: list[bytes] = []
        error_message: Optional[str] = None
        outcome = ExecutionOutcome.PASS

        try:
            with socket.create_connection(
                (self.host, self.port), timeout=self.timeout_seconds
            ) as sock:
                sock.settimeout(self.timeout_seconds)
                sock.sendall(payload)
                # Read available response bytes until server closes or short read timeout
                sock.settimeout(min(0.5, self.timeout_seconds))
                while True:
                    try:
                        chunk = sock.recv(4096)
                        if not chunk:
                            break
                        response_chunks.append(chunk)
                    except socket.timeout:
                        break
        except socket.timeout as exc:
            outcome = ExecutionOutcome.TIMEOUT
            error_message = f"Socket timeout: {exc}"
        except OSError as exc:
            outcome = ExecutionOutcome.CONNECTION_ERROR
            error_message = f"Connection error: {exc}"

        duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
        raw_response = b"".join(response_chunks)
        frames = parse_http2_frames(raw_response)

        if outcome == ExecutionOutcome.PASS:
            for frame in frames:
                if frame["type"] in {"GOAWAY", "RST_STREAM"} and frame.get("error_code", 0) != 0:
                    outcome = ExecutionOutcome.PROTOCOL_ERROR
                    break

        healthy_after: Optional[bool] = None
        if health_check_fn is not None:
            healthy_after = health_check_fn()
            if not healthy_after:
                outcome = ExecutionOutcome.ABNORMAL_EXIT
                error_message = (
                    (error_message + "; " if error_message else "")
                    + "Target failed post-execution health check"
                )

        return ExecutionResult(
            test_id=test_case.test_id,
            test_name=test_case.name,
            outcome=outcome,
            duration_ms=duration_ms,
            bytes_sent=len(payload),
            bytes_received=len(raw_response),
            response_preview_hex=raw_response[:64].hex(),
            http2_frames_received=frames,
            error_message=error_message,
            target_healthy_after=healthy_after,
        )
