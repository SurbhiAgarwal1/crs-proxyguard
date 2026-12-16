"""Tests for HPACK encoding/decoding and structure-aware HTTP/2 test generation."""

from pathlib import Path

import pytest

from crs.executor.runner import HTTP2_CLIENT_PREFACE, parse_http2_frames
from crs.generator.hpack import (
    HPACKDecodeError,
    decode_hpack_block,
    encode_hpack_int,
    encode_indexed_header,
    encode_literal_header,
)
from crs.generator.http2_generator import Http2TestGenerator, load_corpus, save_corpus


def test_hpack_valid_roundtrip() -> None:
    block = (
        encode_indexed_header(2)
        + encode_indexed_header(6)
        + encode_literal_header(":authority", "localhost")
        + encode_indexed_header(4)
    )
    decoded = decode_hpack_block(block)
    assert decoded == [
        (":method", "GET"),
        (":scheme", "http"),
        (":authority", "localhost"),
        (":path", "/"),
    ]


def test_hpack_rejects_index_zero() -> None:
    with pytest.raises(HPACKDecodeError, match="index 0"):
        decode_hpack_block(b"\x80")


def test_hpack_rejects_out_of_bounds_index() -> None:
    with pytest.raises(HPACKDecodeError, match="out of static table range"):
        decode_hpack_block(encode_hpack_int(9999, 7, 0x80))


def test_hpack_rejects_truncated_literal() -> None:
    with pytest.raises(HPACKDecodeError, match="Truncated HPACK string"):
        decode_hpack_block(b"\x00\x04x-pg\x3cabc")


def test_http2_generator_is_deterministic_and_structured() -> None:
    suite_a = Http2TestGenerator(seed=42).generate_suite()
    suite_b = Http2TestGenerator(seed=42).generate_suite()

    assert len(suite_a) == 22
    assert [c.payload_hex for c in suite_a] == [c.payload_hex for c in suite_b]

    categories = {c.category for c in suite_a}
    assert categories == {
        "http2-baseline",
        "http2-frame-parsing",
        "http2-hpack-parsing",
        "http2-stream-state",
    }

    # Every generated test case starts with the valid RFC 9113 client preface
    for tc in suite_a:
        raw = tc.payload_bytes
        assert raw.startswith(HTTP2_CLIENT_PREFACE)
        frames = parse_http2_frames(raw[len(HTTP2_CLIENT_PREFACE) :])
        assert len(frames) >= 1
        assert frames[0]["type"] == "SETTINGS"


def test_corpus_save_and_load_roundtrip(tmp_path: Path) -> None:
    cases = Http2TestGenerator(seed=7).generate_suite()
    manifest = save_corpus(cases, tmp_path / "corpus")
    assert manifest.is_file()

    reloaded = load_corpus(tmp_path / "corpus")
    assert len(reloaded) == len(cases)
    assert [c.test_id for c in reloaded] == [c.test_id for c in cases]
    assert [c.payload_hex for c in reloaded] == [c.payload_hex for c in cases]
