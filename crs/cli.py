"""Command-line interface for crs-proxyguard."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Optional

from crs.analyzer.nginx_h2_analyzer import NginxHttp2Analyzer
from crs.core.config import load_config
from crs.core.orchestrator import CampaignOrchestrator
from crs.demo_server import run_demo_server
from crs.executor.nginx_target import DockerUnavailableError, NginxTargetManager
from crs.executor.runner import TcpFrameRunner
from crs.generator.http2_generator import Http2TestGenerator, load_corpus, save_corpus
from crs.integration.libcrs_adapter import validate_crs_yaml


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="crs-proxyguard",
        description="crs-proxyguard: Specialized CRS prototype for NGINX HTTP/2 testing.",
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="Enable debug logging."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_cmd = sub.add_parser("run", help="Run a local or OSS-CRS testing campaign.")
    run_cmd.add_argument("--config", type=Path, default=None)
    run_cmd.add_argument("--no-container", action="store_true")
    run_cmd.add_argument("--output-dir", type=Path, default=None)
    run_cmd.add_argument("--source-dir", type=Path, default=None)

    analyze_cmd = sub.add_parser(
        "analyze", help="Analyze NGINX HTTP/2 C source files and emit attack-surface JSON."
    )
    analyze_cmd.add_argument("--source-dir", type=Path, required=True)
    analyze_cmd.add_argument("--output", type=Path, default=None)

    gen_cmd = sub.add_parser(
        "generate", help="Generate deterministic HTTP/2 + HPACK test corpus."
    )
    gen_cmd.add_argument("--seed", type=int, default=42)
    gen_cmd.add_argument("--output-dir", type=Path, required=True)

    replay_cmd = sub.add_parser(
        "replay", help="Replay a single saved corpus test case against a local endpoint."
    )
    replay_cmd.add_argument("--corpus", type=Path, required=True)
    replay_cmd.add_argument("--test-id", type=str, required=True)
    replay_cmd.add_argument("--host", type=str, default="127.0.0.1")
    replay_cmd.add_argument("--port", type=int, default=18080)

    check_cmd = sub.add_parser(
        "check-target", help="Check Docker availability and target configuration."
    )
    check_cmd.add_argument("--config", type=Path, default=None)

    val_cmd = sub.add_parser(
        "validate-crs-yaml",
        help="Validate oss-crs/crs.yaml against upstream OSS-CRS schema rules.",
    )
    val_cmd.add_argument(
        "--file",
        type=Path,
        default=Path("oss-crs/crs.yaml"),
    )

    demo_cmd = sub.add_parser(
        "demo-server",
        help="Start the strictly read-only demonstration report viewer (no testing endpoints).",
    )
    demo_cmd.add_argument("--host", type=str, default=None)
    demo_cmd.add_argument("--port", type=int, default=None)
    demo_cmd.add_argument("--reports-dir", type=Path, default=Path("reports"))
    demo_cmd.add_argument("--crs-yaml", type=Path, default=Path("oss-crs/crs.yaml"))

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if args.command == "demo-server":
        run_demo_server(
            host=args.host,
            port=args.port,
            reports_dir=args.reports_dir,
            crs_yaml_path=args.crs_yaml,
        )
        return 0

    if args.command == "validate-crs-yaml":
        errors = validate_crs_yaml(args.file)
        if errors:
            for err in errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 1
        print(f"OK: {args.file} is valid against OSS-CRS CRSConfig schema.")
        return 0

    if args.command == "analyze":
        graph = NginxHttp2Analyzer().analyze_directory(args.source_dir)
        payload = graph.model_dump_json(indent=2)
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(payload, encoding="utf-8")
            print(f"Wrote attack-surface graph to {args.output}")
        else:
            print(payload)
        return 0

    if args.command == "generate":
        cases = Http2TestGenerator(seed=args.seed).generate_suite()
        manifest_path = save_corpus(cases, args.output_dir)
        print(
            json.dumps(
                {
                    "seed": args.seed,
                    "generated_count": len(cases),
                    "manifest": str(manifest_path),
                },
                indent=2,
            )
        )
        return 0

    if args.command == "replay":
        if args.host not in {"127.0.0.1", "localhost", "::1"}:
            print("ERROR: Replay host must be a local loopback address.", file=sys.stderr)
            return 2
        cases = load_corpus(args.corpus)
        match = next((c for c in cases if c.test_id == args.test_id), None)
        if match is None:
            print(f"ERROR: Test ID {args.test_id!r} not found in {args.corpus}", file=sys.stderr)
            return 1
        runner = TcpFrameRunner(host=args.host, port=args.port)
        res = runner.execute(match)
        print(res.model_dump_json(indent=2))
        return 0

    if args.command == "check-target":
        cfg = load_config(args.config)
        docker_ok = NginxTargetManager.is_docker_available()
        status = {
            "docker_available": docker_ok,
            "target": cfg.target.model_dump(),
        }
        print(json.dumps(status, indent=2))
        return 0 if docker_ok else 1

    if args.command == "run":
        cfg = load_config(args.config)
        if args.no_container:
            cfg.target.manage_container = False
        if args.output_dir is not None:
            cfg.output_dir = str(args.output_dir)
        if args.source_dir is not None:
            cfg.source_dir = str(args.source_dir)

        orchestrator = CampaignOrchestrator(cfg)
        try:
            report = orchestrator.run_campaign()
        except DockerUnavailableError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

        print(
            json.dumps(
                {
                    "campaign_id": report.campaign_id,
                    "total_executed": report.total_executed,
                    "outcome_counts": report.outcome_counts,
                    "classification_counts": report.classification_counts,
                    "report_dir": str(Path(cfg.output_dir) / report.campaign_id),
                },
                indent=2,
            )
        )
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
