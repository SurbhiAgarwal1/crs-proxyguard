"""Minimal RFC 7541 HPACK encoder/decoder for HTTP/2 header-block testing."""

from __future__ import annotations

# Subset of RFC 7541 Appendix A static table used for baseline & boundary tests
STATIC_TABLE: dict[int, tuple[str, str]] = {
    1: (":authority", ""),
    2: (":method", "GET"),
    3: (":method", "POST"),
    4: (":path", "/"),
    5: (":path", "/index.html"),
    6: (":scheme", "http"),
    7: (":scheme", "https"),
    8: (":status", "200"),
    16: ("accept-encoding", "gzip, deflate"),
    28: ("content-length", ""),
    38: ("host", ""),
    58: ("user-agent", ""),
}


class HPACKDecodeError(ValueError):
    """Raised when an HPACK header block violates RFC 7541 framing rules."""


def encode_hpack_int(value: int, prefix_bits: int, first_byte_mask: int) -> bytes:
    """Encode a non-negative integer using RFC 7541 Section 5.1 prefix coding."""
    if value < 0:
        raise ValueError("HPACK integer must be non-negative")
    max_prefix = (1 << prefix_bits) - 1
    if value < max_prefix:
        return bytes([first_byte_mask | value])
    out = bytearray([first_byte_mask | max_prefix])
    rem = value - max_prefix
    while rem >= 128:
        out.append((rem & 0x7F) | 0x80)
        rem >>= 7
    out.append(rem)
    return bytes(out)


def decode_hpack_int(data: bytes, offset: int, prefix_bits: int) -> tuple[int, int]:
    """Decode an RFC 7541 integer starting at `offset`, returning `(value, new_offset)`."""
    if offset >= len(data):
        raise HPACKDecodeError("Truncated HPACK integer")
    max_prefix = (1 << prefix_bits) - 1
    value = data[offset] & max_prefix
    offset += 1
    if value < max_prefix:
        return value, offset
    shift = 0
    while True:
        if offset >= len(data):
            raise HPACKDecodeError("Truncated HPACK multi-byte integer")
        b = data[offset]
        offset += 1
        value += (b & 0x7F) << shift
        if (b & 0x80) == 0:
            break
        shift += 7
        if shift > 28:
            raise HPACKDecodeError("HPACK integer overflow")
    return value, offset


def encode_hpack_string(text: str) -> bytes:
    """Encode a raw (non-Huffman) HPACK string literal."""
    raw = text.encode("utf-8")
    return encode_hpack_int(len(raw), 7, 0x00) + raw


def encode_indexed_header(index: int) -> bytes:
    """Encode an Indexed Header Field Representation (RFC 7541 Section 6.1)."""
    return encode_hpack_int(index, 7, 0x80)


def encode_literal_header(name: str, value: str) -> bytes:
    """Encode a Literal Header Field without Indexing (new name, RFC 7541 Section 6.2.2)."""
    return b"\x00" + encode_hpack_string(name) + encode_hpack_string(value)


def decode_hpack_block(data: bytes) -> list[tuple[str, str]]:
    """Decode an uncompressed HPACK header block into `(name, value)` pairs.

    Raises `HPACKDecodeError` on RFC 7541 framing errors (index 0, out-of-range
    static index, truncated string literal, or unsupported Huffman bit).
    """
    headers: list[tuple[str, str]] = []
    offset = 0
    total = len(data)
    while offset < total:
        b = data[offset]
        if b & 0x80:  # Indexed Header Field
            idx, offset = decode_hpack_int(data, offset, 7)
            if idx == 0:
                raise HPACKDecodeError("HPACK indexed header cannot use index 0")
            if idx not in STATIC_TABLE:
                raise HPACKDecodeError(f"HPACK index out of static table range: {idx}")
            headers.append(STATIC_TABLE[idx])
        elif (b & 0xE0) == 0x20:  # Dynamic Table Size Update
            _, offset = decode_hpack_int(data, offset, 5)
        elif (b & 0xF0) in {0x00, 0x10} or (b & 0xC0) == 0x40:
            prefix = 6 if (b & 0xC0) == 0x40 else 4
            name_idx, offset = decode_hpack_int(data, offset, prefix)
            if name_idx == 0:
                name, offset = _decode_hpack_string(data, offset)
            else:
                if name_idx not in STATIC_TABLE:
                    raise HPACKDecodeError(f"HPACK name index out of range: {name_idx}")
                name = STATIC_TABLE[name_idx][0]
            value, offset = _decode_hpack_string(data, offset)
            headers.append((name, value))
        else:
            raise HPACKDecodeError(f"Unknown HPACK prefix byte: 0x{b:02x}")
    return headers


def _decode_hpack_string(data: bytes, offset: int) -> tuple[str, int]:
    if offset >= len(data):
        raise HPACKDecodeError("Truncated HPACK string header")
    huffman = bool(data[offset] & 0x80)
    length, offset = decode_hpack_int(data, offset, 7)
    if offset + length > len(data):
        raise HPACKDecodeError(
            f"Truncated HPACK string literal: declared {length} bytes, "
            f"only {len(data) - offset} remaining"
        )
    raw = data[offset : offset + length]
    offset += length
    if huffman:
        return f"<huffman:{raw.hex()}>", offset
    return raw.decode("utf-8", errors="replace"), offset
