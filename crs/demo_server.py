"""Minimal read-only demonstration server for crs-proxyguard.

Strictly exposes read-only campaign reports, evidence summaries, and health
status. Never exposes test execution, Docker control, fuzzing, or target
probing endpoints.
"""

from __future__ import annotations

import html
import json
import logging
import os
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from crs import __version__
from crs.integration.libcrs_adapter import validate_crs_yaml

logger = logging.getLogger(__name__)

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def _load_report_summaries(reports_dir: Path) -> list[dict[str, Any]]:
    summaries: list[dict[str, Any]] = []
    if not reports_dir.is_dir():
        return summaries
    for entry in sorted(reports_dir.iterdir(), reverse=True):
        if not entry.is_dir():
            continue
        report_file = entry / "campaign_report.json"
        if not report_file.is_file():
            continue
        try:
            data = json.loads(report_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        summaries.append(
            {
                "campaign_id": data.get("campaign_id", entry.name),
                "campaign_name": data.get("campaign_name", ""),
                "mode": data.get("mode", ""),
                "target": data.get("target_metadata", {}).get("target_name", ""),
                "target_version": data.get("target_metadata", {}).get("nginx_version", ""),
                "total_executed": data.get("total_executed", 0),
                "classification_counts": data.get("classification_counts", {}),
                "outcome_counts": data.get("outcome_counts", {}),
                "finished_at": data.get("finished_at", ""),
            }
        )
    return summaries


def create_demo_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    reports_dir: Path = Path("reports"),
    crs_yaml_path: Path = Path("oss-crs/crs.yaml"),
) -> ThreadingHTTPServer:
    """Create a configured, strictly read-only demonstration HTTP server."""
    resolved_reports = reports_dir.resolve()
    resolved_crs_yaml = crs_yaml_path.resolve()

    class ReadOnlyDemoHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            logger.info("%s - %s", self.address_string(), format % args)

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, status: int, document: str) -> None:
            body = document.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"

            if path == "/health":
                crs_errors = validate_crs_yaml(resolved_crs_yaml)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "service": "crs-proxyguard-demo",
                        "version": __version__,
                        "mode": "read-only-demo",
                        "testing_endpoints_exposed": False,
                        "oss_crs_manifest_valid": len(crs_errors) == 0,
                        "reports_available": len(_load_report_summaries(resolved_reports)),
                    },
                )
                return

            if path == "/api/reports":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "mode": "read-only-demo",
                        "reports": _load_report_summaries(resolved_reports),
                    },
                )
                return

            if path.startswith("/api/reports/"):
                campaign_id = path[len("/api/reports/") :]
                if not _SAFE_ID_RE.match(campaign_id):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid campaign_id"})
                    return
                evidence_file = (resolved_reports / campaign_id / "evidence.json").resolve()
                if not str(evidence_file).startswith(str(resolved_reports)) or not evidence_file.is_file():
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Report not found"})
                    return
                try:
                    data = json.loads(evidence_file.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Failed to read report"})
                    return
                self._send_json(HTTPStatus.OK, data)
                return

            if path == "/":
                summaries = _load_report_summaries(resolved_reports)
                crs_ok = len(validate_crs_yaml(resolved_crs_yaml)) == 0
                rows = []
                for s in summaries:
                    cid = html.escape(str(s["campaign_id"]))
                    tgt = html.escape(f"{s['target']} ({s['target_version']})")
                    counts = html.escape(json.dumps(s["classification_counts"]))
                    rows.append(
                        f"<tr><td><a href='/api/reports/{cid}'>{cid}</a></td>"
                        f"<td>{tgt}</td><td>{int(s['total_executed'])}</td>"
                        f"<td><code>{counts}</code></td></tr>"
                    )
                table_html = (
                    "<table><thead><tr><th>Campaign ID</th><th>Target</th>"
                    "<th>Executed</th><th>Classifications</th></tr></thead><tbody>"
                    + "".join(rows)
                    + "</tbody></table>"
                    if rows
                    else "<p>No saved campaign reports found in reports/.</p>"
                )
                page = (
                    "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
                    "<title>crs-proxyguard — Read-Only Demo</title>"
                    "<style>body{font-family:system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;line-height:1.5}"
                    "table{border-collapse:collapse;width:100%}th,td{border:1px solid #ddd;padding:8px;text-align:left}"
                    "code{background:#f4f4f4;padding:2px 4px;border-radius:3px}</style></head><body>"
                    "<h1>crs-proxyguard (Read-Only Demonstration Viewer)</h1>"
                    "<p>Specialized OpenSSF OSS-CRS research prototype targeting NGINX HTTP/2 framing, "
                    "HPACK header parsing, and stream state-machine anomalies.</p>"
                    f"<p><strong>Version:</strong> {html.escape(__version__)} | "
                    f"<strong>OSS-CRS Manifest Valid:</strong> {crs_ok} | "
                    "<strong>Live Testing Endpoints Exposed:</strong> False (isolated locally)</p>"
                    "<h2>API Endpoints (Read-Only)</h2><ul>"
                    "<li><a href='/health'><code>GET /health</code></a></li>"
                    "<li><a href='/api/reports'><code>GET /api/reports</code></a></li>"
                    "</ul>"
                    f"<h2>Saved Campaign Evidence ({len(summaries)})</h2>{table_html}"
                    "</body></html>"
                )
                self._send_html(HTTPStatus.OK, page)
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        def do_POST(self) -> None:
            self._send_json(
                HTTPStatus.METHOD_NOT_ALLOWED,
                {"error": "Read-only demonstration server: mutating requests are disabled."},
            )

        do_PUT = do_POST
        do_DELETE = do_POST
        do_PATCH = do_POST

    return ThreadingHTTPServer((host, port), ReadOnlyDemoHandler)


def run_demo_server(
    host: str | None = None,
    port: int | None = None,
    reports_dir: Path = Path("reports"),
    crs_yaml_path: Path = Path("oss-crs/crs.yaml"),
) -> None:
    """Start the read-only demonstration server using env or explicit host/port."""
    bind_host = host or os.environ.get("HOST", "127.0.0.1")
    bind_port = port if port is not None else int(os.environ.get("PORT", "8000"))
    server = create_demo_server(
        host=bind_host,
        port=bind_port,
        reports_dir=reports_dir,
        crs_yaml_path=crs_yaml_path,
    )
    logger.info("Starting read-only demo viewer on http://%s:%d", bind_host, bind_port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
