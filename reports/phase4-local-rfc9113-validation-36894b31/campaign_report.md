# Campaign Report: `phase4-local-rfc9113-validation-36894b31`

- **Campaign Name:** phase4-local-rfc9113-validation
- **Mode:** standalone
- **Seed:** 42
- **Target:** local-rfc9113-validator-fixture (`local-fixture-docker-stopped`)
- **Endpoint:** `127.0.0.1:51604`
- **Started:** 2026-12-16T10:24:26.216169+00:00
- **Finished:** 2026-12-16T10:24:26.592749+00:00
- **Total Executed:** 22

## Detection Classification Summary

| Classification | Count |
|---|---|
| `clean_pass` | 4 |
| `expected_protocol_anomaly` | 18 |

## Execution Outcome Summary

| Outcome | Count |
|---|---|
| `pass` | 4 |
| `protocol_error` | 18 |

## Execution Results

| Test ID | Name | Outcome | Duration (ms) | Bytes Sent | Bytes Recv | Frames |
|---|---|---|---|---|---|---|
| `h2-base-001` | `valid_preface_and_settings` | `pass` | 2.11 | 33 | 18 | SETTINGS, SETTINGS |
| `h2-base-002` | `valid_get_request_stream_1` | `pass` | 15.67 | 67 | 28 | SETTINGS, SETTINGS, HEADERS |
| `h2-base-003` | `valid_ping_roundtrip` | `pass` | 14.54 | 50 | 35 | SETTINGS, SETTINGS, PING |
| `h2-frame-001` | `settings_on_nonzero_stream` | `protocol_error` | 15.46 | 42 | 35 | SETTINGS, SETTINGS, GOAWAY |
| `h2-frame-002` | `settings_invalid_length_5_bytes` | `protocol_error` | 14.97 | 47 | 35 | SETTINGS, SETTINGS, GOAWAY |
| `h2-frame-003` | `settings_ack_with_nonzero_payload` | `protocol_error` | 14.37 | 48 | 35 | SETTINGS, SETTINGS, GOAWAY |
| `h2-frame-004` | `ping_invalid_payload_length` | `protocol_error` | 16.07 | 46 | 35 | SETTINGS, SETTINGS, GOAWAY |
| `h2-frame-005` | `padded_data_pad_length_exceeds_payload` | `protocol_error` | 1.83 | 80 | 45 | SETTINGS, SETTINGS, HEADERS, GOAWAY |
| `h2-hpack-001` | `hpack_invalid_index_zero` | `protocol_error` | 15.36 | 43 | 35 | SETTINGS, SETTINGS, GOAWAY |
| `h2-hpack-002` | `hpack_out_of_bounds_index` | `protocol_error` | 2.18 | 45 | 35 | SETTINGS, SETTINGS, GOAWAY |
| `h2-hpack-003` | `hpack_truncated_literal_value` | `protocol_error` | 1.80 | 52 | 35 | SETTINGS, SETTINGS, GOAWAY |
| `h2-hpack-004` | `hpack_duplicate_method_pseudo_header` | `protocol_error` | 1.75 | 68 | 35 | SETTINGS, SETTINGS, GOAWAY |
| `h2-hpack-005` | `hpack_uppercase_header_name` | `protocol_error` | 1.51 | 83 | 35 | SETTINGS, SETTINGS, GOAWAY |
| `h2-hpack-006` | `continuation_interrupted_by_ping` | `protocol_error` | 20.13 | 84 | 35 | SETTINGS, SETTINGS, GOAWAY |
| `h2-state-001` | `headers_on_stream_zero` | `protocol_error` | 2.12 | 67 | 35 | SETTINGS, SETTINGS, GOAWAY |
| `h2-state-002` | `headers_on_even_client_stream_id` | `protocol_error` | 3.11 | 67 | 35 | SETTINGS, SETTINGS, GOAWAY |
| `h2-state-003` | `data_on_idle_stream` | `protocol_error` | 25.72 | 51 | 35 | SETTINGS, SETTINGS, GOAWAY |
| `h2-state-004` | `window_update_zero_increment` | `protocol_error` | 15.35 | 46 | 35 | SETTINGS, SETTINGS, GOAWAY |
| `h2-state-005` | `window_update_overflow_max_int31` | `protocol_error` | 14.78 | 46 | 35 | SETTINGS, SETTINGS, GOAWAY |
| `h2-state-006` | `priority_self_dependency` | `protocol_error` | 15.80 | 47 | 35 | SETTINGS, SETTINGS, GOAWAY |
| `h2-state-007` | `rst_stream_on_idle_stream` | `protocol_error` | 15.54 | 46 | 35 | SETTINGS, SETTINGS, GOAWAY |
| `h2-mut-001` | `seeded_unknown_frame_type_0xfe` | `pass` | 16.38 | 80 | 28 | SETTINGS, SETTINGS, HEADERS |

## Notes

- Deterministic mode (LLM disabled).
- No NGINX source tree configured; skipped static attack-surface graph.
