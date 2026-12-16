# Structured Execution Evidence: `proxyguard-phase3-smoke-e06f0d6d`

- **Target:** `nginx` (`1.27-alpine`)
- **Endpoint:** `127.0.0.1:18080`
- **Total Records:** 22

## Classification Breakdown

| Classification | Count |
|---|---|
| `clean_pass` | 7 |
| `expected_protocol_anomaly` | 15 |

## Per-Test Evidence

### `h2-base-001` — `valid_preface_and_settings`

- **Category:** `http2-baseline`
- **Objective:** Valid RFC 9113 connection preface + empty SETTINGS frame.
- **Expected Behavior:** Server sends SETTINGS frame and stays healthy.
- **Input Artifact:** `corpus/h2-base-001.bin` (33 bytes)
- **Execution Outcome:** `pass` (504.16 ms)
- **Detection Classification:** `clean_pass`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-base-001 --host 127.0.0.1 --port 18080`

### `h2-base-002` — `valid_get_request_stream_1`

- **Category:** `http2-baseline`
- **Objective:** Valid HTTP/2 GET / request using HPACK-encoded pseudo-headers on stream 1.
- **Expected Behavior:** Server responds with HEADERS (:status 200) and DATA on stream 1.
- **Input Artifact:** `corpus/h2-base-002.bin` (67 bytes)
- **Execution Outcome:** `pass` (512.11 ms)
- **Detection Classification:** `clean_pass`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, HEADERS, DATA
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-base-002 --host 127.0.0.1 --port 18080`

### `h2-base-003` — `valid_ping_roundtrip`

- **Category:** `http2-baseline`
- **Objective:** Valid 8-byte PING frame on stream 0 after SETTINGS.
- **Expected Behavior:** Server responds with PING ACK carrying identical 8-byte payload.
- **Input Artifact:** `corpus/h2-base-003.bin` (50 bytes)
- **Execution Outcome:** `pass` (505.83 ms)
- **Detection Classification:** `clean_pass`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, PING
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-base-003 --host 127.0.0.1 --port 18080`

### `h2-frame-001` — `settings_on_nonzero_stream`

- **Category:** `http2-frame-parsing`
- **Objective:** SETTINGS frame with stream_id=1 (RFC 9113 Sec 6.5 violation).
- **Expected Behavior:** Server rejects cleanly with GOAWAY PROTOCOL_ERROR.
- **Input Artifact:** `corpus/h2-frame-001.bin` (42 bytes)
- **Execution Outcome:** `protocol_error` (46.92 ms)
- **Detection Classification:** `expected_protocol_anomaly`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY(err=1)
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-frame-001 --host 127.0.0.1 --port 18080`

### `h2-frame-002` — `settings_invalid_length_5_bytes`

- **Category:** `http2-frame-parsing`
- **Objective:** SETTINGS payload of 5 bytes (must be a multiple of 6 bytes).
- **Expected Behavior:** Server rejects cleanly with GOAWAY FRAME_SIZE_ERROR.
- **Input Artifact:** `corpus/h2-frame-002.bin` (47 bytes)
- **Execution Outcome:** `protocol_error` (21.92 ms)
- **Detection Classification:** `expected_protocol_anomaly`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY(err=6)
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-frame-002 --host 127.0.0.1 --port 18080`

### `h2-frame-003` — `settings_ack_with_nonzero_payload`

- **Category:** `http2-frame-parsing`
- **Objective:** SETTINGS frame with ACK flag set and 6-byte payload.
- **Expected Behavior:** Server rejects cleanly with GOAWAY FRAME_SIZE_ERROR.
- **Input Artifact:** `corpus/h2-frame-003.bin` (48 bytes)
- **Execution Outcome:** `protocol_error` (22.20 ms)
- **Detection Classification:** `expected_protocol_anomaly`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY(err=6)
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-frame-003 --host 127.0.0.1 --port 18080`

### `h2-frame-004` — `ping_invalid_payload_length`

- **Category:** `http2-frame-parsing`
- **Objective:** PING frame with 4-byte payload instead of required 8 bytes.
- **Expected Behavior:** Server rejects cleanly with GOAWAY FRAME_SIZE_ERROR.
- **Input Artifact:** `corpus/h2-frame-004.bin` (46 bytes)
- **Execution Outcome:** `protocol_error` (5.23 ms)
- **Detection Classification:** `expected_protocol_anomaly`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY(err=6)
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-frame-004 --host 127.0.0.1 --port 18080`

### `h2-frame-005` — `padded_data_pad_length_exceeds_payload`

- **Category:** `http2-frame-parsing`
- **Objective:** DATA frame with PADDED flag where pad_length (20) exceeds total payload length (4).
- **Expected Behavior:** Server rejects cleanly with GOAWAY PROTOCOL_ERROR without buffer over-read.
- **Input Artifact:** `corpus/h2-frame-005.bin` (80 bytes)
- **Execution Outcome:** `protocol_error` (4.38 ms)
- **Detection Classification:** `expected_protocol_anomaly`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, HEADERS, DATA, RST_STREAM(err=0), GOAWAY(err=1)
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-frame-005 --host 127.0.0.1 --port 18080`

### `h2-hpack-001` — `hpack_invalid_index_zero`

- **Category:** `http2-hpack-parsing`
- **Objective:** HEADERS frame containing HPACK indexed header with index 0 (0x80).
- **Expected Behavior:** Server rejects cleanly with GOAWAY COMPRESSION_ERROR.
- **Input Artifact:** `corpus/h2-hpack-001.bin` (43 bytes)
- **Execution Outcome:** `protocol_error` (7.22 ms)
- **Detection Classification:** `expected_protocol_anomaly`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY(err=9)
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-hpack-001 --host 127.0.0.1 --port 18080`

### `h2-hpack-002` — `hpack_out_of_bounds_index`

- **Category:** `http2-hpack-parsing`
- **Objective:** HEADERS frame referencing HPACK index 9999 beyond static/dynamic table.
- **Expected Behavior:** Server rejects cleanly with GOAWAY COMPRESSION_ERROR.
- **Input Artifact:** `corpus/h2-hpack-002.bin` (45 bytes)
- **Execution Outcome:** `protocol_error` (4.24 ms)
- **Detection Classification:** `expected_protocol_anomaly`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY(err=9)
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-hpack-002 --host 127.0.0.1 --port 18080`

### `h2-hpack-003` — `hpack_truncated_literal_value`

- **Category:** `http2-hpack-parsing`
- **Objective:** HEADERS frame with literal header declaring 60-byte value but only 3 bytes present.
- **Expected Behavior:** Server rejects cleanly with GOAWAY COMPRESSION_ERROR.
- **Input Artifact:** `corpus/h2-hpack-003.bin` (52 bytes)
- **Execution Outcome:** `protocol_error` (6.74 ms)
- **Detection Classification:** `expected_protocol_anomaly`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY(err=6)
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-hpack-003 --host 127.0.0.1 --port 18080`

### `h2-hpack-004` — `hpack_duplicate_method_pseudo_header`

- **Category:** `http2-hpack-parsing`
- **Objective:** HEADERS frame sending duplicate :method pseudo-headers on stream 1.
- **Expected Behavior:** Server rejects malformed request with RST_STREAM/GOAWAY PROTOCOL_ERROR.
- **Input Artifact:** `corpus/h2-hpack-004.bin` (68 bytes)
- **Execution Outcome:** `protocol_error` (3.46 ms)
- **Detection Classification:** `expected_protocol_anomaly`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, HEADERS, DATA, GOAWAY(err=1)
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-hpack-004 --host 127.0.0.1 --port 18080`

### `h2-hpack-005` — `hpack_uppercase_header_name`

- **Category:** `http2-hpack-parsing`
- **Objective:** HEADERS frame with uppercase header name 'X-Upper-Test' (RFC 9113 Sec 8.2.1 violation).
- **Expected Behavior:** Server rejects stream with PROTOCOL_ERROR.
- **Input Artifact:** `corpus/h2-hpack-005.bin` (83 bytes)
- **Execution Outcome:** `pass` (506.60 ms)
- **Detection Classification:** `clean_pass`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, HEADERS, DATA
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-hpack-005 --host 127.0.0.1 --port 18080`

### `h2-hpack-006` — `continuation_interrupted_by_ping`

- **Category:** `http2-hpack-parsing`
- **Objective:** HEADERS without END_HEADERS followed by PING instead of CONTINUATION.
- **Expected Behavior:** Server rejects connection with GOAWAY PROTOCOL_ERROR.
- **Input Artifact:** `corpus/h2-hpack-006.bin` (84 bytes)
- **Execution Outcome:** `protocol_error` (13.58 ms)
- **Detection Classification:** `expected_protocol_anomaly`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY(err=1)
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-hpack-006 --host 127.0.0.1 --port 18080`

### `h2-state-001` — `headers_on_stream_zero`

- **Category:** `http2-stream-state`
- **Objective:** HEADERS frame sent on connection stream 0.
- **Expected Behavior:** Server rejects connection with GOAWAY PROTOCOL_ERROR.
- **Input Artifact:** `corpus/h2-state-001.bin` (67 bytes)
- **Execution Outcome:** `protocol_error` (4.51 ms)
- **Detection Classification:** `expected_protocol_anomaly`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY(err=1)
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-state-001 --host 127.0.0.1 --port 18080`

### `h2-state-002` — `headers_on_even_client_stream_id`

- **Category:** `http2-stream-state`
- **Objective:** HEADERS frame initiated by client using even stream_id=2.
- **Expected Behavior:** Server rejects connection with GOAWAY PROTOCOL_ERROR.
- **Input Artifact:** `corpus/h2-state-002.bin` (67 bytes)
- **Execution Outcome:** `protocol_error` (6.78 ms)
- **Detection Classification:** `expected_protocol_anomaly`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY(err=1)
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-state-002 --host 127.0.0.1 --port 18080`

### `h2-state-003` — `data_on_idle_stream`

- **Category:** `http2-stream-state`
- **Objective:** DATA frame sent on idle stream_id=3 without prior HEADERS.
- **Expected Behavior:** Server rejects connection with GOAWAY PROTOCOL_ERROR.
- **Input Artifact:** `corpus/h2-state-003.bin` (51 bytes)
- **Execution Outcome:** `pass` (530.32 ms)
- **Detection Classification:** `clean_pass`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-state-003 --host 127.0.0.1 --port 18080`

### `h2-state-004` — `window_update_zero_increment`

- **Category:** `http2-stream-state`
- **Objective:** WINDOW_UPDATE frame with increment=0 on stream 0.
- **Expected Behavior:** Server rejects connection with GOAWAY PROTOCOL_ERROR.
- **Input Artifact:** `corpus/h2-state-004.bin` (46 bytes)
- **Execution Outcome:** `protocol_error` (2.88 ms)
- **Detection Classification:** `expected_protocol_anomaly`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY(err=1)
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-state-004 --host 127.0.0.1 --port 18080`

### `h2-state-005` — `window_update_overflow_max_int31`

- **Category:** `http2-stream-state`
- **Objective:** WINDOW_UPDATE frame with increment=0x7FFFFFFF causing flow-control window > 2^31-1.
- **Expected Behavior:** Server rejects connection with GOAWAY FLOW_CONTROL_ERROR.
- **Input Artifact:** `corpus/h2-state-005.bin` (46 bytes)
- **Execution Outcome:** `protocol_error` (4.14 ms)
- **Detection Classification:** `expected_protocol_anomaly`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY(err=3)
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-state-005 --host 127.0.0.1 --port 18080`

### `h2-state-006` — `priority_self_dependency`

- **Category:** `http2-stream-state`
- **Objective:** PRIORITY frame on stream 1 declaring dependency on itself (stream 1).
- **Expected Behavior:** Server rejects stream/connection with PROTOCOL_ERROR.
- **Input Artifact:** `corpus/h2-state-006.bin` (47 bytes)
- **Execution Outcome:** `protocol_error` (7.69 ms)
- **Detection Classification:** `expected_protocol_anomaly`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY(err=1)
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-state-006 --host 127.0.0.1 --port 18080`

### `h2-state-007` — `rst_stream_on_idle_stream`

- **Category:** `http2-stream-state`
- **Objective:** RST_STREAM sent on idle stream_id=5 before stream creation.
- **Expected Behavior:** Server rejects connection with GOAWAY PROTOCOL_ERROR.
- **Input Artifact:** `corpus/h2-state-007.bin` (46 bytes)
- **Execution Outcome:** `pass` (519.18 ms)
- **Detection Classification:** `clean_pass`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-state-007 --host 127.0.0.1 --port 18080`

### `h2-mut-001` — `seeded_unknown_frame_type_0xfe`

- **Category:** `http2-frame-parsing`
- **Objective:** Seeded (seed=42) unknown HTTP/2 frame type 0xfe with 4-byte payload followed by valid GET on stream 1.
- **Expected Behavior:** Server ignores unknown extension frame (RFC 9113 Sec 4.1) and serves stream 1.
- **Input Artifact:** `corpus/h2-mut-001.bin` (80 bytes)
- **Execution Outcome:** `pass` (507.47 ms)
- **Detection Classification:** `clean_pass`
- **Observed HTTP/2 Frames:** SETTINGS, WINDOW_UPDATE, SETTINGS, HEADERS, DATA
- **Error Details:** none
- **Reproduction:** `python -m crs replay --corpus reports\proxyguard-phase3-smoke-e06f0d6d\corpus --test-id h2-mut-001 --host 127.0.0.1 --port 18080`

