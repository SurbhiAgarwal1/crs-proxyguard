"""Tests for NGINX HTTP/2 static attack-surface analyzer."""

from pathlib import Path

from crs.analyzer.nginx_h2_analyzer import NginxHttp2Analyzer
from crs.cli import main

SAMPLE_NGX_H2_C = """
static u_char *
ngx_http_v2_state_head(ngx_http_v2_connection_t *h2c, u_char *pos, u_char *end)
{
    switch (h2c->state.type) {
    case NGX_HTTP_V2_HEADERS_FRAME:
        h2c->state.handler = ngx_http_v2_state_headers;
        break;
    case NGX_HTTP_V2_WINDOW_UPDATE_FRAME:
        h2c->state.handler = ngx_http_v2_state_window_update;
        break;
    case NGX_HTTP_V2_SETTINGS_FRAME:
        h2c->state.handler = ngx_http_v2_state_settings;
        break;
    }
    return pos;
}

static u_char *
ngx_http_v2_state_headers(ngx_http_v2_connection_t *h2c, u_char *pos, u_char *end)
{
    void *buf = ngx_palloc(h2c->pool, h2c->state.padding);
    (void) buf;
    h2c->state.handler = ngx_http_v2_state_header_block;
    return pos;
}

static u_char *
ngx_http_v2_state_window_update(ngx_http_v2_connection_t *h2c, u_char *pos, u_char *end)
{
    h2c->send_window += 1;
    return pos;
}
"""


def test_analyzer_extracts_handlers_frames_and_transitions(tmp_path: Path) -> None:
    v2_dir = tmp_path / "src" / "http" / "v2"
    v2_dir.mkdir(parents=True)
    (v2_dir / "ngx_http_v2.c").write_text(SAMPLE_NGX_H2_C, encoding="utf-8")

    graph = NginxHttp2Analyzer().analyze_directory(tmp_path)

    assert graph.summary["files_count"] == 1
    assert graph.summary["functions_count"] >= 3
    assert graph.summary["protocol_frames_count"] == 3
    assert graph.summary["state_transitions_count"] == 4
    assert graph.summary["functions_with_static_indicators"] == 2

    node_ids = {n.node_id for n in graph.nodes}
    assert "func:ngx_http_v2_state_head" in node_ids
    assert "func:ngx_http_v2_state_headers" in node_ids
    assert "func:ngx_http_v2_state_window_update" in node_ids
    assert "frame:NGX_HTTP_V2_WINDOW_UPDATE_FRAME" in node_ids

    win_node = next(n for n in graph.nodes if n.node_id == "func:ngx_http_v2_state_window_update")
    assert "send_window" in win_node.static_indicators

    transitions = {
        (e.source, e.target) for e in graph.edges if e.relation == "transitions_to"
    }
    assert ("func:ngx_http_v2_state_head", "func:ngx_http_v2_state_headers") in transitions
    assert ("func:ngx_http_v2_state_headers", "func:ngx_http_v2_state_header_block") in transitions


def test_cli_analyze_writes_json_file(tmp_path: Path) -> None:
    v2_dir = tmp_path / "src" / "http" / "v2"
    v2_dir.mkdir(parents=True)
    (v2_dir / "ngx_http_v2.c").write_text(SAMPLE_NGX_H2_C, encoding="utf-8")
    out_file = tmp_path / "graph.json"

    rc = main(["analyze", "--source-dir", str(tmp_path), "--output", str(out_file)])
    assert rc == 0
    assert out_file.is_file()
    assert "ngx_http_v2_state_window_update" in out_file.read_text(encoding="utf-8")
