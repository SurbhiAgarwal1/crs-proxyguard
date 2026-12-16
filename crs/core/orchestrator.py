"""Central orchestration engine for crs-proxyguard testing campaigns."""

from __future__ import annotations

import logging
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from crs.analyzer.nginx_h2_analyzer import NginxHttp2Analyzer
from crs.core.models import (
    CampaignConfig,
    CampaignReport,
    DetectionClassification,
    EvidenceRecord,
    ExecutionOutcome,
    ExecutionResult,
    TestCase,
)
from crs.executor.nginx_target import NginxTargetManager
from crs.executor.runner import (
    HTTP2_CLIENT_PREFACE,
    TcpFrameRunner,
    build_http2_frame,
)
from crs.generator.http2_generator import Http2TestGenerator, save_corpus
from crs.integration.libcrs_adapter import LibCRSAdapter

logger = logging.getLogger(__name__)


def build_phase3_baseline_cases() -> list[TestCase]:
    """Return minimal, deterministic HTTP/2 smoke test cases (kept for compatibility)."""
    settings_frame = build_http2_frame(frame_type=0x4, flags=0x0, stream_id=0, payload=b"")
    ping_frame = build_http2_frame(
        frame_type=0x6, flags=0x0, stream_id=0, payload=b"pg-ping!"
    )
    bad_settings_stream_frame = build_http2_frame(
        frame_type=0x4, flags=0x0, stream_id=1, payload=b""
    )

    return [
        TestCase(
            test_id="h2-smoke-001",
            name="valid_preface_and_empty_settings",
            description="Send RFC 9113 client connection preface followed by an empty SETTINGS frame.",
            category="http2-baseline",
            payload_hex=(HTTP2_CLIENT_PREFACE + settings_frame).hex(),
            expected_behavior="Server responds with SETTINGS frame(s) and keeps worker healthy.",
        ),
        TestCase(
            test_id="h2-smoke-002",
            name="valid_preface_settings_and_ping",
            description="Send client preface, empty SETTINGS, and an 8-byte PING frame on stream 0.",
            category="http2-baseline",
            payload_hex=(HTTP2_CLIENT_PREFACE + settings_frame + ping_frame).hex(),
            expected_behavior="Server responds with SETTINGS and PING ACK.",
        ),
        TestCase(
            test_id="h2-smoke-003",
            name="settings_on_nonzero_stream_protocol_error",
            description="Send SETTINGS frame with stream_id=1 (RFC 9113 Section 6.5 PROTOCOL_ERROR).",
            category="http2-protocol-validation",
            payload_hex=(HTTP2_CLIENT_PREFACE + settings_frame + bad_settings_stream_frame).hex(),
            expected_behavior="Server cleanly rejects with GOAWAY PROTOCOL_ERROR without crashing.",
        ),
    ]


def classify_detection(
    test_case: TestCase,
    result: ExecutionResult,
    reproduced_crash: bool = False,
) -> DetectionClassification:
    """Classify an execution result honestly without fabricating findings."""
    if reproduced_crash and result.outcome in {
        ExecutionOutcome.CRASH,
        ExecutionOutcome.ABNORMAL_EXIT,
    }:
        return DetectionClassification.CONFIRMED_VULNERABILITY
    if result.outcome in {ExecutionOutcome.CRASH, ExecutionOutcome.ABNORMAL_EXIT}:
        return DetectionClassification.INCONCLUSIVE
    if result.outcome == ExecutionOutcome.PROTOCOL_ERROR:
        if test_case.category == "http2-baseline":
            return DetectionClassification.FAILED_TEST
        return DetectionClassification.EXPECTED_PROTOCOL_ANOMALY
    if result.outcome == ExecutionOutcome.CONNECTION_ERROR:
        return DetectionClassification.FAILED_TEST
    if result.outcome == ExecutionOutcome.TIMEOUT:
        return DetectionClassification.INCONCLUSIVE
    return DetectionClassification.CLEAN_PASS


class CampaignOrchestrator:
    """Coordinates analysis, test generation, execution, evidence, and OSS-CRS export."""

    def __init__(
        self,
        config: CampaignConfig,
        target_manager: Optional[NginxTargetManager] = None,
        runner: Optional[TcpFrameRunner] = None,
        libcrs: Optional[LibCRSAdapter] = None,
    ) -> None:
        self.config = config
        self.target_manager = (
            target_manager
            if target_manager is not None
            else NginxTargetManager(config.target)
        )
        self.runner = (
            runner
            if runner is not None
            else TcpFrameRunner(
                host=config.target.host,
                port=config.target.http2_port,
                timeout_seconds=config.target.request_timeout_seconds,
            )
        )
        self.libcrs = libcrs if libcrs is not None else LibCRSAdapter()

    def run_campaign(
        self,
        test_cases: Optional[list[TestCase]] = None,
    ) -> CampaignReport:
        """Execute a complete campaign and write JSON/Markdown reports + evidence."""
        campaign_id = f"{self.config.campaign_name}-{uuid.uuid4().hex[:8]}"
        started_at = datetime.now(timezone.utc).isoformat()
        report_dir = Path(self.config.output_dir) / campaign_id
        corpus_dir = report_dir / "corpus"

        cases = (
            test_cases
            if test_cases is not None
            else Http2TestGenerator(seed=self.config.seed).generate_suite()
        )
        save_corpus(cases, corpus_dir)

        notes: list[str] = []
        if self.config.llm.enabled:
            notes.append("LLM reasoning configured; Phase 6 reasoning module not yet implemented.")
        else:
            notes.append("Deterministic mode (LLM disabled).")

        # Optional static attack-surface analysis when source directory is available
        attack_surface_summary: Optional[dict] = None
        src_dir_str = self.config.source_dir or self.libcrs.env.target_source
        if src_dir_str and Path(src_dir_str).exists():
            graph = NginxHttp2Analyzer().analyze_directory(Path(src_dir_str))
            attack_surface_summary = graph.summary
            report_dir.mkdir(parents=True, exist_ok=True)
            (report_dir / "attack_surface.json").write_text(
                graph.model_dump_json(indent=2), encoding="utf-8"
            )
            notes.append(f"Static attack-surface analysis completed on {src_dir_str}.")
        else:
            notes.append("No NGINX source tree configured; skipped static attack-surface graph.")

        started_container = False
        try:
            if self.config.target.manage_container:
                metadata = self.target_manager.start()
                started_container = True
            else:
                metadata = self.target_manager.inspect_metadata()

            results: list[ExecutionResult] = []
            evidence_records: list[EvidenceRecord] = []

            for tc in cases:
                logger.info("Executing test case %s (%s)", tc.test_id, tc.name)
                result = self.runner.execute(
                    tc,
                    health_check_fn=(
                        self.target_manager.health_check
                        if self.config.target.manage_container
                        else None
                    ),
                )
                results.append(result)

                logs_excerpt = ""
                if started_container and result.outcome in {
                    ExecutionOutcome.ABNORMAL_EXIT,
                    ExecutionOutcome.CRASH,
                    ExecutionOutcome.PROTOCOL_ERROR,
                }:
                    logs_excerpt = self.target_manager.collect_logs(tail=20)

                classification = classify_detection(tc, result, reproduced_crash=False)
                repro_cmd = (
                    f"python -m crs replay --corpus {corpus_dir} "
                    f"--test-id {tc.test_id} "
                    f"--host {self.config.target.host} "
                    f"--port {self.config.target.http2_port}"
                )
                evidence_records.append(
                    EvidenceRecord(
                        test_id=tc.test_id,
                        test_name=tc.name,
                        category=tc.category,
                        objective=tc.description,
                        expected_behavior=tc.expected_behavior,
                        target_endpoint=f"{metadata.host}:{metadata.http2_port}",
                        target_version=metadata.nginx_version,
                        input_payload_file=f"corpus/{tc.test_id}.bin",
                        input_bytes_sent=result.bytes_sent,
                        execution_outcome=result.outcome,
                        detection_classification=classification,
                        duration_ms=result.duration_ms,
                        bytes_received=result.bytes_received,
                        http2_frames_received=result.http2_frames_received,
                        error_message=result.error_message,
                        target_healthy_after=result.target_healthy_after,
                        target_logs_excerpt=logs_excerpt,
                        reproduction_command=repro_cmd,
                        timestamp=result.timestamp,
                    )
                )

            finished_at = datetime.now(timezone.utc).isoformat()
            outcome_counts = dict(Counter(r.outcome.value for r in results))
            classification_counts = dict(
                Counter(e.detection_classification.value for e in evidence_records)
            )

            report = CampaignReport(
                campaign_id=campaign_id,
                campaign_name=self.config.campaign_name,
                mode=self.config.mode,
                seed=self.config.seed,
                started_at=started_at,
                finished_at=finished_at,
                target_metadata=metadata,
                total_executed=len(results),
                outcome_counts=outcome_counts,
                classification_counts=classification_counts,
                attack_surface_summary=attack_surface_summary,
                results=results,
                evidence=evidence_records,
                notes=notes,
            )

            self._write_reports(report, report_dir)
            if self.config.mode == "oss-crs" and self.libcrs.is_active:
                for tc in cases:
                    self.libcrs.submit("seed", corpus_dir / f"{tc.test_id}.bin")
                for ev in evidence_records:
                    if ev.detection_classification == DetectionClassification.CONFIRMED_VULNERABILITY:
                        self.libcrs.submit("pov", corpus_dir / f"{ev.test_id}.bin")
                self.libcrs.submit("report", report_dir)

            return report
        finally:
            if started_container:
                self.target_manager.stop()

    def _write_reports(self, report: CampaignReport, out_dir: Path) -> Path:
        out_dir.mkdir(parents=True, exist_ok=True)

        (out_dir / "campaign_report.json").write_text(
            report.model_dump_json(indent=2), encoding="utf-8"
        )
        (out_dir / "campaign_report.md").write_text(
            self._render_markdown(report), encoding="utf-8"
        )

        evidence_json = [e.model_dump() for e in report.evidence]
        import json

        (out_dir / "evidence.json").write_text(
            json.dumps(
                {
                    "campaign_id": report.campaign_id,
                    "target": report.target_metadata.model_dump(),
                    "classification_counts": report.classification_counts,
                    "records": evidence_json,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        (out_dir / "evidence.md").write_text(
            self._render_evidence_markdown(report), encoding="utf-8"
        )
        return out_dir

    @staticmethod
    def _render_markdown(report: CampaignReport) -> str:
        lines = [
            f"# Campaign Report: `{report.campaign_id}`",
            "",
            f"- **Campaign Name:** {report.campaign_name}",
            f"- **Mode:** {report.mode}",
            f"- **Seed:** {report.seed}",
            f"- **Target:** {report.target_metadata.target_name} (`{report.target_metadata.nginx_version}`)",
            f"- **Endpoint:** `{report.target_metadata.host}:{report.target_metadata.http2_port}`",
            f"- **Started:** {report.started_at}",
            f"- **Finished:** {report.finished_at}",
            f"- **Total Executed:** {report.total_executed}",
            "",
            "## Detection Classification Summary",
            "",
            "| Classification | Count |",
            "|---|---|",
        ]
        for cls_name, count in sorted(report.classification_counts.items()):
            lines.append(f"| `{cls_name}` | {count} |")

        lines.extend(
            [
                "",
                "## Execution Outcome Summary",
                "",
                "| Outcome | Count |",
                "|---|---|",
            ]
        )
        for outcome, count in sorted(report.outcome_counts.items()):
            lines.append(f"| `{outcome}` | {count} |")

        lines.extend(
            [
                "",
                "## Execution Results",
                "",
                "| Test ID | Name | Outcome | Duration (ms) | Bytes Sent | Bytes Recv | Frames |",
                "|---|---|---|---|---|---|---|",
            ]
        )
        for r in report.results:
            frame_types = ", ".join(f["type"] for f in r.http2_frames_received) or "-"
            lines.append(
                f"| `{r.test_id}` | `{r.test_name}` | `{r.outcome.value}` | "
                f"{r.duration_ms:.2f} | {r.bytes_sent} | {r.bytes_received} | {frame_types} |"
            )

        if report.notes:
            lines.extend(["", "## Notes", ""])
            for note in report.notes:
                lines.append(f"- {note}")

        return "\n".join(lines) + "\n"

    @staticmethod
    def _render_evidence_markdown(report: CampaignReport) -> str:
        lines = [
            f"# Structured Execution Evidence: `{report.campaign_id}`",
            "",
            f"- **Target:** `{report.target_metadata.target_name}` (`{report.target_metadata.nginx_version}`)",
            f"- **Endpoint:** `{report.target_metadata.host}:{report.target_metadata.http2_port}`",
            f"- **Total Records:** {len(report.evidence)}",
            "",
            "## Classification Breakdown",
            "",
            "| Classification | Count |",
            "|---|---|",
        ]
        for k, v in sorted(report.classification_counts.items()):
            lines.append(f"| `{k}` | {v} |")

        lines.extend(["", "## Per-Test Evidence", ""])
        for ev in report.evidence:
            frames = ", ".join(
                f"{f['type']}(err={f['error_code']})" if "error_code" in f else f["type"]
                for f in ev.http2_frames_received
            ) or "none"
            lines.extend(
                [
                    f"### `{ev.test_id}` — `{ev.test_name}`",
                    "",
                    f"- **Category:** `{ev.category}`",
                    f"- **Objective:** {ev.objective}",
                    f"- **Expected Behavior:** {ev.expected_behavior}",
                    f"- **Input Artifact:** `{ev.input_payload_file}` ({ev.input_bytes_sent} bytes)",
                    f"- **Execution Outcome:** `{ev.execution_outcome.value}` ({ev.duration_ms:.2f} ms)",
                    f"- **Detection Classification:** `{ev.detection_classification.value}`",
                    f"- **Observed HTTP/2 Frames:** {frames}",
                    f"- **Error Details:** {ev.error_message or 'none'}",
                    f"- **Reproduction:** `{ev.reproduction_command}`",
                    "",
                ]
            )
        return "\n".join(lines) + "\n"
