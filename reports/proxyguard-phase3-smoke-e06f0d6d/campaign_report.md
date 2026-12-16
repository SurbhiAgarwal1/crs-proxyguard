# Campaign Report: `proxyguard-phase3-smoke-e06f0d6d`

- **Campaign Name:** proxyguard-phase3-smoke
- **Mode:** standalone
- **Seed:** 42
- **Target:** nginx (`1.27-alpine`)
- **Endpoint:** `127.0.0.1:18080`
- **Started:** 2026-12-16T11:04:13.599028+00:00
- **Finished:** 2026-12-16T11:04:41.321503+00:00
- **Total Executed:** 22

## Detection Classification Summary

| Classification | Count |
|---|---|
| `clean_pass` | 7 |
| `expected_protocol_anomaly` | 15 |

## Execution Outcome Summary

| Outcome | Count |
|---|---|
| `pass` | 7 |
| `protocol_error` | 15 |

## Execution Results

| Test ID | Name | Outcome | Duration (ms) | Bytes Sent | Bytes Recv | Frames |
|---|---|---|---|---|---|---|
| `h2-base-001` | `valid_preface_and_settings` | `pass` | 504.16 | 33 | 49 | SETTINGS, WINDOW_UPDATE, SETTINGS |
| `h2-base-002` | `valid_get_request_stream_1` | `pass` | 512.11 | 67 | 133 | SETTINGS, WINDOW_UPDATE, SETTINGS, HEADERS, DATA |
| `h2-base-003` | `valid_ping_roundtrip` | `pass` | 505.83 | 50 | 66 | SETTINGS, WINDOW_UPDATE, SETTINGS, PING |
| `h2-frame-001` | `settings_on_nonzero_stream` | `protocol_error` | 46.92 | 42 | 66 | SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY |
| `h2-frame-002` | `settings_invalid_length_5_bytes` | `protocol_error` | 21.92 | 47 | 66 | SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY |
| `h2-frame-003` | `settings_ack_with_nonzero_payload` | `protocol_error` | 22.20 | 48 | 66 | SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY |
| `h2-frame-004` | `ping_invalid_payload_length` | `protocol_error` | 5.23 | 46 | 66 | SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY |
| `h2-frame-005` | `padded_data_pad_length_exceeds_payload` | `protocol_error` | 4.38 | 80 | 163 | SETTINGS, WINDOW_UPDATE, SETTINGS, HEADERS, DATA, RST_STREAM, GOAWAY |
| `h2-hpack-001` | `hpack_invalid_index_zero` | `protocol_error` | 7.22 | 43 | 66 | SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY |
| `h2-hpack-002` | `hpack_out_of_bounds_index` | `protocol_error` | 4.24 | 45 | 66 | SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY |
| `h2-hpack-003` | `hpack_truncated_literal_value` | `protocol_error` | 6.74 | 52 | 66 | SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY |
| `h2-hpack-004` | `hpack_duplicate_method_pseudo_header` | `protocol_error` | 3.46 | 68 | 291 | SETTINGS, WINDOW_UPDATE, SETTINGS, HEADERS, DATA, GOAWAY |
| `h2-hpack-005` | `hpack_uppercase_header_name` | `pass` | 506.60 | 83 | 274 | SETTINGS, WINDOW_UPDATE, SETTINGS, HEADERS, DATA |
| `h2-hpack-006` | `continuation_interrupted_by_ping` | `protocol_error` | 13.58 | 84 | 66 | SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY |
| `h2-state-001` | `headers_on_stream_zero` | `protocol_error` | 4.51 | 67 | 66 | SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY |
| `h2-state-002` | `headers_on_even_client_stream_id` | `protocol_error` | 6.78 | 67 | 66 | SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY |
| `h2-state-003` | `data_on_idle_stream` | `pass` | 530.32 | 51 | 49 | SETTINGS, WINDOW_UPDATE, SETTINGS |
| `h2-state-004` | `window_update_zero_increment` | `protocol_error` | 2.88 | 46 | 66 | SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY |
| `h2-state-005` | `window_update_overflow_max_int31` | `protocol_error` | 4.14 | 46 | 66 | SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY |
| `h2-state-006` | `priority_self_dependency` | `protocol_error` | 7.69 | 47 | 66 | SETTINGS, WINDOW_UPDATE, SETTINGS, GOAWAY |
| `h2-state-007` | `rst_stream_on_idle_stream` | `pass` | 519.18 | 46 | 49 | SETTINGS, WINDOW_UPDATE, SETTINGS |
| `h2-mut-001` | `seeded_unknown_frame_type_0xfe` | `pass` | 507.47 | 80 | 133 | SETTINGS, WINDOW_UPDATE, SETTINGS, HEADERS, DATA |

## Notes

- Deterministic mode (LLM disabled).
- No NGINX source tree configured; skipped static attack-surface graph.
