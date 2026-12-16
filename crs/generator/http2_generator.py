"""Structure-aware HTTP/2 test-case generator targeting NGINX `src/http/v2/`."""

from __future__ import annotations

import json
import random
import struct
from pathlib import Path

from crs.core.models import TestCase
from crs.executor.runner import HTTP2_CLIENT_PREFACE, build_http2_frame
from crs.generator.hpack import (
    encode_hpack_int,
    encode_indexed_header,
    encode_literal_header,
)

# RFC 9113 Frame Types
FRAME_DATA = 0x0
FRAME_HEADERS = 0x1
FRAME_PRIORITY = 0x2
FRAME_RST_STREAM = 0x3
FRAME_SETTINGS = 0x4
FRAME_PING = 0x6
FRAME_GOAWAY = 0x7
FRAME_WINDOW_UPDATE = 0x8
FRAME_CONTINUATION = 0x9

# Flags
FLAG_END_STREAM = 0x1
FLAG_ACK = 0x1
FLAG_END_HEADERS = 0x4
FLAG_PADDED = 0x8


def _valid_get_header_block(authority: str = "localhost", path: str = "/") -> bytes:
    """Build a valid RFC 7541 HPACK header block for `GET <path>`."""
    parts = [
        encode_indexed_header(2),  # :method: GET
        encode_indexed_header(6),  # :scheme: http
        encode_literal_header(":authority", authority),
    ]
    if path == "/":
        parts.append(encode_indexed_header(4))  # :path: /
    else:
        parts.append(encode_literal_header(":path", path))
    return b"".join(parts)


class Http2TestGenerator:
    """Deterministic, structure-aware HTTP/2 test-case generator."""

    def __init__(self, seed: int = 42) -> None:
        self.seed = seed
        self._rng = random.Random(seed)

    def generate_suite(self) -> list[TestCase]:
        """Generate deterministic baseline + targeted HTTP/2 protocol test cases."""
        settings_empty = build_http2_frame(FRAME_SETTINGS, 0x0, 0, b"")
        preface = HTTP2_CLIENT_PREFACE + settings_empty

        cases: list[TestCase] = []

        # --- 1. Baseline valid HTTP/2 sequences ---
        cases.append(
            TestCase(
                test_id="h2-base-001",
                name="valid_preface_and_settings",
                description="Valid RFC 9113 connection preface + empty SETTINGS frame.",
                category="http2-baseline",
                payload_hex=preface.hex(),
                expected_behavior="Server sends SETTINGS frame and stays healthy.",
            )
        )
        cases.append(
            TestCase(
                test_id="h2-base-002",
                name="valid_get_request_stream_1",
                description="Valid HTTP/2 GET / request using HPACK-encoded pseudo-headers on stream 1.",
                category="http2-baseline",
                payload_hex=(
                    preface
                    + build_http2_frame(
                        FRAME_HEADERS,
                        FLAG_END_HEADERS | FLAG_END_STREAM,
                        1,
                        _valid_get_header_block(),
                    )
                ).hex(),
                expected_behavior="Server responds with HEADERS (:status 200) and DATA on stream 1.",
            )
        )
        cases.append(
            TestCase(
                test_id="h2-base-003",
                name="valid_ping_roundtrip",
                description="Valid 8-byte PING frame on stream 0 after SETTINGS.",
                category="http2-baseline",
                payload_hex=(
                    preface
                    + build_http2_frame(FRAME_PING, 0x0, 0, b"pg-seed!")
                ).hex(),
                expected_behavior="Server responds with PING ACK carrying identical 8-byte payload.",
            )
        )

        # --- 2. HTTP/2 binary frame parsing boundary cases ---
        cases.append(
            TestCase(
                test_id="h2-frame-001",
                name="settings_on_nonzero_stream",
                description="SETTINGS frame with stream_id=1 (RFC 9113 Sec 6.5 violation).",
                category="http2-frame-parsing",
                payload_hex=(
                    preface + build_http2_frame(FRAME_SETTINGS, 0x0, 1, b"")
                ).hex(),
                expected_behavior="Server rejects cleanly with GOAWAY PROTOCOL_ERROR.",
            )
        )
        cases.append(
            TestCase(
                test_id="h2-frame-002",
                name="settings_invalid_length_5_bytes",
                description="SETTINGS payload of 5 bytes (must be a multiple of 6 bytes).",
                category="http2-frame-parsing",
                payload_hex=(
                    preface + build_http2_frame(FRAME_SETTINGS, 0x0, 0, b"\x00\x01\x00\x00\x01")
                ).hex(),
                expected_behavior="Server rejects cleanly with GOAWAY FRAME_SIZE_ERROR.",
            )
        )
        cases.append(
            TestCase(
                test_id="h2-frame-003",
                name="settings_ack_with_nonzero_payload",
                description="SETTINGS frame with ACK flag set and 6-byte payload.",
                category="http2-frame-parsing",
                payload_hex=(
                    preface
                    + build_http2_frame(
                        FRAME_SETTINGS, FLAG_ACK, 0, struct.pack("!HI", 0x3, 64)
                    )
                ).hex(),
                expected_behavior="Server rejects cleanly with GOAWAY FRAME_SIZE_ERROR.",
            )
        )
        cases.append(
            TestCase(
                test_id="h2-frame-004",
                name="ping_invalid_payload_length",
                description="PING frame with 4-byte payload instead of required 8 bytes.",
                category="http2-frame-parsing",
                payload_hex=(
                    preface + build_http2_frame(FRAME_PING, 0x0, 0, b"1234")
                ).hex(),
                expected_behavior="Server rejects cleanly with GOAWAY FRAME_SIZE_ERROR.",
            )
        )
        cases.append(
            TestCase(
                test_id="h2-frame-005",
                name="padded_data_pad_length_exceeds_payload",
                description="DATA frame with PADDED flag where pad_length (20) exceeds total payload length (4).",
                category="http2-frame-parsing",
                payload_hex=(
                    preface
                    + build_http2_frame(
                        FRAME_HEADERS,
                        FLAG_END_HEADERS,
                        1,
                        _valid_get_header_block(),
                    )
                    + build_http2_frame(
                        FRAME_DATA, FLAG_PADDED | FLAG_END_STREAM, 1, b"\x14abc"
                    )
                ).hex(),
                expected_behavior="Server rejects cleanly with GOAWAY PROTOCOL_ERROR without buffer over-read.",
            )
        )

        # --- 3. HPACK header compression & validation boundary cases ---
        cases.append(
            TestCase(
                test_id="h2-hpack-001",
                name="hpack_invalid_index_zero",
                description="HEADERS frame containing HPACK indexed header with index 0 (0x80).",
                category="http2-hpack-parsing",
                payload_hex=(
                    preface
                    + build_http2_frame(
                        FRAME_HEADERS,
                        FLAG_END_HEADERS | FLAG_END_STREAM,
                        1,
                        b"\x80",
                    )
                ).hex(),
                expected_behavior="Server rejects cleanly with GOAWAY COMPRESSION_ERROR.",
            )
        )
        cases.append(
            TestCase(
                test_id="h2-hpack-002",
                name="hpack_out_of_bounds_index",
                description="HEADERS frame referencing HPACK index 9999 beyond static/dynamic table.",
                category="http2-hpack-parsing",
                payload_hex=(
                    preface
                    + build_http2_frame(
                        FRAME_HEADERS,
                        FLAG_END_HEADERS | FLAG_END_STREAM,
                        1,
                        encode_hpack_int(9999, 7, 0x80),
                    )
                ).hex(),
                expected_behavior="Server rejects cleanly with GOAWAY COMPRESSION_ERROR.",
            )
        )
        cases.append(
            TestCase(
                test_id="h2-hpack-003",
                name="hpack_truncated_literal_value",
                description="HEADERS frame with literal header declaring 60-byte value but only 3 bytes present.",
                category="http2-hpack-parsing",
                payload_hex=(
                    preface
                    + build_http2_frame(
                        FRAME_HEADERS,
                        FLAG_END_HEADERS | FLAG_END_STREAM,
                        1,
                        b"\x00\x04x-pg\x3cabc",
                    )
                ).hex(),
                expected_behavior="Server rejects cleanly with GOAWAY COMPRESSION_ERROR.",
            )
        )
        cases.append(
            TestCase(
                test_id="h2-hpack-004",
                name="hpack_duplicate_method_pseudo_header",
                description="HEADERS frame sending duplicate :method pseudo-headers on stream 1.",
                category="http2-hpack-parsing",
                payload_hex=(
                    preface
                    + build_http2_frame(
                        FRAME_HEADERS,
                        FLAG_END_HEADERS | FLAG_END_STREAM,
                        1,
                        encode_indexed_header(2) + _valid_get_header_block(),
                    )
                ).hex(),
                expected_behavior="Server rejects malformed request with RST_STREAM/GOAWAY PROTOCOL_ERROR.",
            )
        )
        cases.append(
            TestCase(
                test_id="h2-hpack-005",
                name="hpack_uppercase_header_name",
                description="HEADERS frame with uppercase header name 'X-Upper-Test' (RFC 9113 Sec 8.2.1 violation).",
                category="http2-hpack-parsing",
                payload_hex=(
                    preface
                    + build_http2_frame(
                        FRAME_HEADERS,
                        FLAG_END_HEADERS | FLAG_END_STREAM,
                        1,
                        _valid_get_header_block()
                        + encode_literal_header("X-Upper-Test", "1"),
                    )
                ).hex(),
                expected_behavior="Server rejects stream with PROTOCOL_ERROR.",
            )
        )
        cases.append(
            TestCase(
                test_id="h2-hpack-006",
                name="continuation_interrupted_by_ping",
                description="HEADERS without END_HEADERS followed by PING instead of CONTINUATION.",
                category="http2-hpack-parsing",
                payload_hex=(
                    preface
                    + build_http2_frame(
                        FRAME_HEADERS, 0x0, 1, _valid_get_header_block()
                    )
                    + build_http2_frame(FRAME_PING, 0x0, 0, b"12345678")
                ).hex(),
                expected_behavior="Server rejects connection with GOAWAY PROTOCOL_ERROR.",
            )
        )

        # --- 4. Stream-state & flow-control boundary cases ---
        cases.append(
            TestCase(
                test_id="h2-state-001",
                name="headers_on_stream_zero",
                description="HEADERS frame sent on connection stream 0.",
                category="http2-stream-state",
                payload_hex=(
                    preface
                    + build_http2_frame(
                        FRAME_HEADERS,
                        FLAG_END_HEADERS | FLAG_END_STREAM,
                        0,
                        _valid_get_header_block(),
                    )
                ).hex(),
                expected_behavior="Server rejects connection with GOAWAY PROTOCOL_ERROR.",
            )
        )
        cases.append(
            TestCase(
                test_id="h2-state-002",
                name="headers_on_even_client_stream_id",
                description="HEADERS frame initiated by client using even stream_id=2.",
                category="http2-stream-state",
                payload_hex=(
                    preface
                    + build_http2_frame(
                        FRAME_HEADERS,
                        FLAG_END_HEADERS | FLAG_END_STREAM,
                        2,
                        _valid_get_header_block(),
                    )
                ).hex(),
                expected_behavior="Server rejects connection with GOAWAY PROTOCOL_ERROR.",
            )
        )
        cases.append(
            TestCase(
                test_id="h2-state-003",
                name="data_on_idle_stream",
                description="DATA frame sent on idle stream_id=3 without prior HEADERS.",
                category="http2-stream-state",
                payload_hex=(
                    preface
                    + build_http2_frame(FRAME_DATA, FLAG_END_STREAM, 3, b"idle-data")
                ).hex(),
                expected_behavior="Server rejects connection with GOAWAY PROTOCOL_ERROR.",
            )
        )
        cases.append(
            TestCase(
                test_id="h2-state-004",
                name="window_update_zero_increment",
                description="WINDOW_UPDATE frame with increment=0 on stream 0.",
                category="http2-stream-state",
                payload_hex=(
                    preface
                    + build_http2_frame(
                        FRAME_WINDOW_UPDATE, 0x0, 0, struct.pack("!I", 0)
                    )
                ).hex(),
                expected_behavior="Server rejects connection with GOAWAY PROTOCOL_ERROR.",
            )
        )
        cases.append(
            TestCase(
                test_id="h2-state-005",
                name="window_update_overflow_max_int31",
                description="WINDOW_UPDATE frame with increment=0x7FFFFFFF causing flow-control window > 2^31-1.",
                category="http2-stream-state",
                payload_hex=(
                    preface
                    + build_http2_frame(
                        FRAME_WINDOW_UPDATE, 0x0, 0, struct.pack("!I", 0x7FFFFFFF)
                    )
                ).hex(),
                expected_behavior="Server rejects connection with GOAWAY FLOW_CONTROL_ERROR.",
            )
        )
        cases.append(
            TestCase(
                test_id="h2-state-006",
                name="priority_self_dependency",
                description="PRIORITY frame on stream 1 declaring dependency on itself (stream 1).",
                category="http2-stream-state",
                payload_hex=(
                    preface
                    + build_http2_frame(
                        FRAME_PRIORITY, 0x0, 1, struct.pack("!IB", 1, 16)
                    )
                ).hex(),
                expected_behavior="Server rejects stream/connection with PROTOCOL_ERROR.",
            )
        )
        cases.append(
            TestCase(
                test_id="h2-state-007",
                name="rst_stream_on_idle_stream",
                description="RST_STREAM sent on idle stream_id=5 before stream creation.",
                category="http2-stream-state",
                payload_hex=(
                    preface
                    + build_http2_frame(
                        FRAME_RST_STREAM, 0x0, 5, struct.pack("!I", 0x8)
                    )
                ).hex(),
                expected_behavior="Server rejects connection with GOAWAY PROTOCOL_ERROR.",
            )
        )

        # Deterministic seeded mutation: random valid-framed unknown frame type
        unknown_type = self._rng.choice([0x0A, 0x42, 0xFE])
        rand_len = self._rng.randint(1, 16)
        rand_payload = bytes(self._rng.getrandbits(8) for _ in range(rand_len))
        cases.append(
            TestCase(
                test_id="h2-mut-001",
                name=f"seeded_unknown_frame_type_0x{unknown_type:02x}",
                description=(
                    f"Seeded (seed={self.seed}) unknown HTTP/2 frame type 0x{unknown_type:02x} "
                    f"with {rand_len}-byte payload followed by valid GET on stream 1."
                ),
                category="http2-frame-parsing",
                payload_hex=(
                    preface
                    + build_http2_frame(unknown_type, 0x0, 0, rand_payload)
                    + build_http2_frame(
                        FRAME_HEADERS,
                        FLAG_END_HEADERS | FLAG_END_STREAM,
                        1,
                        _valid_get_header_block(),
                    )
                ).hex(),
                expected_behavior="Server ignores unknown extension frame (RFC 9113 Sec 4.1) and serves stream 1.",
            )
        )

        return cases


def save_corpus(test_cases: list[TestCase], output_dir: Path) -> Path:
    """Persist test cases as individual `.bin` payloads plus `corpus_manifest.json`."""
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest: list[dict] = []
    for tc in test_cases:
        bin_path = output_dir / f"{tc.test_id}.bin"
        bin_path.write_bytes(tc.payload_bytes)
        entry = tc.model_dump()
        entry["payload_file"] = bin_path.name
        manifest.append(entry)
    manifest_path = output_dir / "corpus_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest_path


def load_corpus(corpus_dir: Path) -> list[TestCase]:
    """Reload deterministic test cases from `corpus_manifest.json` for replay."""
    manifest_path = corpus_dir / "corpus_manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Corpus manifest not found: {manifest_path}")
    entries = json.loads(manifest_path.read_text(encoding="utf-8"))
    return [TestCase.model_validate(entry) for entry in entries]
