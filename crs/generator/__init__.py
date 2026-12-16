"""Structure-aware HTTP/2 and HPACK test-case generation."""

from crs.generator.hpack import (
    HPACKDecodeError,
    decode_hpack_block,
    encode_indexed_header,
    encode_literal_header,
)
from crs.generator.http2_generator import (
    Http2TestGenerator,
    load_corpus,
    save_corpus,
)

__all__ = [
    "HPACKDecodeError",
    "Http2TestGenerator",
    "decode_hpack_block",
    "encode_indexed_header",
    "encode_literal_header",
    "load_corpus",
    "save_corpus",
]
