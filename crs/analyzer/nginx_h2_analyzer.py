"""Static attack-surface analyzer for NGINX HTTP/2 C source code (`src/http/v2/`).

Parses C source files to identify HTTP/2 frame dispatchers, state-machine
handlers, HPACK decoding functions, flow-control window accounting sites, and
state transitions, emitting a machine-readable graph.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

# Patterns matching NGINX C conventions in src/http/v2/
_FUNC_DEF_RE = re.compile(
    r"^[a-zA-Z_][\w\s\*]*\b(ngx_http_v2_[a-zA-Z0-9_]+)\s*\([^;]*\)\s*\{",
    re.MULTILINE,
)
_STATE_TRANSITION_RE = re.compile(
    r"state\.handler\s*=\s*(ngx_http_v2_state_[a-zA-Z0-9_]+)\s*;"
)
_FRAME_CONST_RE = re.compile(r"\b(NGX_HTTP_V2_[A-Z0-9_]+_FRAME)\b")
_RISK_INDICATOR_RE = re.compile(
    r"\b(send_window|recv_window|ngx_palloc|ngx_pnalloc|huff_decode|padding|rest_len)\b"
)


class AttackSurfaceNode(BaseModel):
    """Node in the static attack-surface graph."""

    node_id: str
    kind: Literal["file", "function", "protocol_frame"]
    name: str
    file_path: str = ""
    line: int = 0
    category: str = "general"
    static_indicators: list[str] = Field(default_factory=list)


class AttackSurfaceEdge(BaseModel):
    """Directed relationship between two attack-surface nodes."""

    source: str
    target: str
    relation: Literal["defines", "transitions_to", "handles_frame"]


class AttackSurfaceGraph(BaseModel):
    """Machine-readable representation of NGINX HTTP/2 attack surface."""

    source_root: str
    files_analyzed: list[str]
    nodes: list[AttackSurfaceNode]
    edges: list[AttackSurfaceEdge]
    summary: dict[str, Any]


def _classify_function(name: str) -> str:
    if name.startswith("ngx_http_v2_state_"):
        return "state_handler"
    if "huff" in name or "table" in name or "header" in name:
        return "hpack_header"
    if "window" in name or "flow" in name:
        return "flow_control"
    if "stream" in name or "rst" in name or "priority" in name:
        return "stream_lifecycle"
    return "http2_core"


class NginxHttp2Analyzer:
    """Inspects NGINX C source files and builds an HTTP/2 attack-surface graph."""

    def analyze_directory(self, source_dir: Path) -> AttackSurfaceGraph:
        """Analyze C/H files under `source_dir` (preferring `src/http/v2/` if present)."""
        root = source_dir.resolve()
        if not root.exists():
            raise FileNotFoundError(f"Source directory not found: {root}")

        h2_subdir = root / "src" / "http" / "v2"
        scan_root = h2_subdir if h2_subdir.is_dir() else root

        c_files = sorted(
            p for p in scan_root.rglob("*") if p.is_file() and p.suffix in {".c", ".h"}
        )

        nodes: dict[str, AttackSurfaceNode] = {}
        edges: list[AttackSurfaceEdge] = []
        edge_seen: set[tuple[str, str, str]] = set()
        files_analyzed: list[str] = []

        def add_edge(src: str, dst: str, rel: Literal["defines", "transitions_to", "handles_frame"]) -> None:
            key = (src, dst, rel)
            if key not in edge_seen:
                edge_seen.add(key)
                edges.append(AttackSurfaceEdge(source=src, target=dst, relation=rel))

        for path in c_files:
            rel_path = str(path.relative_to(root)).replace("\\", "/")
            files_analyzed.append(rel_path)
            file_node_id = f"file:{rel_path}"
            nodes[file_node_id] = AttackSurfaceNode(
                node_id=file_node_id,
                kind="file",
                name=path.name,
                file_path=rel_path,
                category="source_file",
            )

            text = path.read_text(encoding="utf-8", errors="replace")
            matches = list(_FUNC_DEF_RE.finditer(text))

            for idx, m in enumerate(matches):
                func_name = m.group(1)
                start_pos = m.start()
                end_pos = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
                body = text[start_pos:end_pos]
                line_no = text.count("\n", 0, start_pos) + 1

                indicators = sorted(set(_RISK_INDICATOR_RE.findall(body)))
                func_node_id = f"func:{func_name}"
                nodes[func_node_id] = AttackSurfaceNode(
                    node_id=func_node_id,
                    kind="function",
                    name=func_name,
                    file_path=rel_path,
                    line=line_no,
                    category=_classify_function(func_name),
                    static_indicators=indicators,
                )
                add_edge(file_node_id, func_node_id, "defines")

                for next_state in _STATE_TRANSITION_RE.findall(body):
                    target_id = f"func:{next_state}"
                    if target_id not in nodes:
                        nodes[target_id] = AttackSurfaceNode(
                            node_id=target_id,
                            kind="function",
                            name=next_state,
                            category="state_handler",
                        )
                    add_edge(func_node_id, target_id, "transitions_to")

                for frame_const in sorted(set(_FRAME_CONST_RE.findall(body))):
                    frame_id = f"frame:{frame_const}"
                    if frame_id not in nodes:
                        nodes[frame_id] = AttackSurfaceNode(
                            node_id=frame_id,
                            kind="protocol_frame",
                            name=frame_const,
                            category="http2_frame",
                        )
                    add_edge(func_node_id, frame_id, "handles_frame")

        node_list = list(nodes.values())
        summary = {
            "files_count": len(files_analyzed),
            "functions_count": sum(1 for n in node_list if n.kind == "function"),
            "state_handlers_count": sum(
                1 for n in node_list if n.category == "state_handler"
            ),
            "protocol_frames_count": sum(
                1 for n in node_list if n.kind == "protocol_frame"
            ),
            "state_transitions_count": sum(
                1 for e in edges if e.relation == "transitions_to"
            ),
            "functions_with_static_indicators": sum(
                1 for n in node_list if n.kind == "function" and n.static_indicators
            ),
        }

        return AttackSurfaceGraph(
            source_root=str(root),
            files_analyzed=files_analyzed,
            nodes=node_list,
            edges=edges,
            summary=summary,
        )
