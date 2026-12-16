"""Tests for the strictly read-only demonstration server and its security boundaries."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from crs.demo_server import create_demo_server

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def demo_server_url(tmp_path: Path):
    camp_dir = tmp_path / "sample-campaign-001"
    camp_dir.mkdir(parents=True)
    (camp_dir / "campaign_report.json").write_text(
        json.dumps(
            {
                "campaign_id": "sample-campaign-001",
                "campaign_name": "sample",
                "mode": "standalone",
                "target_metadata": {"target_name": "nginx", "nginx_version": "1.27-alpine"},
                "total_executed": 2,
                "classification_counts": {"clean_pass": 1, "expected_protocol_anomaly": 1},
                "outcome_counts": {"pass": 1, "protocol_error": 1},
                "finished_at": "2026-12-16T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    (camp_dir / "evidence.json").write_text(
        json.dumps({"campaign_id": "sample-campaign-001", "records": []}),
        encoding="utf-8",
    )

    server = create_demo_server(
        host="127.0.0.1",
        port=0,
        reports_dir=tmp_path,
        crs_yaml_path=PROJECT_ROOT / "oss-crs" / "crs.yaml",
    )
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()


def test_demo_health_endpoint(demo_server_url: str) -> None:
    with urllib.request.urlopen(f"{demo_server_url}/health", timeout=3) as resp:
        assert resp.status == 200
        data = json.loads(resp.read().decode("utf-8"))
        assert data["status"] == "ok"
        assert data["mode"] == "read-only-demo"
        assert data["testing_endpoints_exposed"] is False
        assert data["oss_crs_manifest_valid"] is True
        assert data["reports_available"] == 1


def test_demo_root_and_reports_endpoints(demo_server_url: str) -> None:
    with urllib.request.urlopen(f"{demo_server_url}/", timeout=3) as resp:
        assert resp.status == 200
        body = resp.read().decode("utf-8")
        assert "Read-Only Demonstration Viewer" in body
        assert "sample-campaign-001" in body

    with urllib.request.urlopen(f"{demo_server_url}/api/reports", timeout=3) as resp:
        assert resp.status == 200
        data = json.loads(resp.read().decode("utf-8"))
        assert len(data["reports"]) == 1
        assert data["reports"][0]["campaign_id"] == "sample-campaign-001"

    with urllib.request.urlopen(
        f"{demo_server_url}/api/reports/sample-campaign-001", timeout=3
    ) as resp:
        assert resp.status == 200
        data = json.loads(resp.read().decode("utf-8"))
        assert data["campaign_id"] == "sample-campaign-001"


def test_demo_blocks_mutations_and_path_traversal(demo_server_url: str) -> None:
    req = urllib.request.Request(f"{demo_server_url}/api/reports", method="POST", data=b"{}")
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req, timeout=3)
    assert exc_info.value.code == 405

    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(f"{demo_server_url}/api/reports/..%2F..%2Fetc", timeout=3)
    assert exc_info.value.code in {400, 404}
