"""Apify Actor and local CLI / MCP entrypoint for US Federal Register Rulemaking Radar."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from src.engine import RadarEngine
from src.mcp_server import run_mcp_http, run_mcp_stdio
from src.models import DEFAULT_DOCUMENT_TYPES, RadarConfig


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="federal-register-rulemaking-radar-mcp",
        description=(
            "Query official unauthenticated US Federal Register JSON APIs "
            "(documents.json, documents/{document_number}.json, agencies.json) for "
            "Final Rules, Proposed Rules, Notices, and Presidential Executive Orders "
            "with 0-100 Regulatory Urgency & Comment Deadline scoring and Zero-PII scrubbing."
        ),
    )
    parser.add_argument(
        "--agencies",
        type=str,
        default="",
        help="Comma-separated federal agency acronyms or slugs (e.g., SEC,FDA,FTC,EPA,OFAC,FCC,CMS).",
    )
    parser.add_argument(
        "--types",
        type=str,
        default=",".join(DEFAULT_DOCUMENT_TYPES),
        help="Comma-separated document types: RULE,PRORULE,NOTICE,PRESDOCU.",
    )
    parser.add_argument(
        "--query",
        type=str,
        default="",
        help="Full-text search phrase for conditions[term].",
    )
    parser.add_argument(
        "--keywords",
        type=str,
        default="",
        help="Comma-separated relevance keywords.",
    )
    parser.add_argument(
        "--document-numbers",
        type=str,
        default="",
        help="Comma-separated Federal Register document numbers for direct detail lookup.",
    )
    parser.add_argument(
        "--cfr-title",
        type=int,
        default=None,
        help="Optional CFR title number filter (1-50).",
    )
    parser.add_argument(
        "--significant-only",
        action="store_true",
        help="Filter for EO 12866 significant regulatory actions only.",
    )
    parser.add_argument(
        "--open-comments-only",
        action="store_true",
        help="Filter for documents with open public comment deadlines on or after today.",
    )
    parser.add_argument(
        "--lookback-days",
        type=int,
        default=30,
        help="Publication lookback window in days (0 disables lower bound).",
    )
    parser.add_argument(
        "--no-detail-enrich",
        action="store_true",
        help="Disable optional /documents/{document_number}.json detail enrichment.",
    )
    parser.add_argument(
        "--max-detail-lookups",
        type=int,
        default=5,
        help="Maximum detail lookups per run (0-25).",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=2,
        help="Maximum documents.json pages (1-5).",
    )
    parser.add_argument(
        "--max-output-items",
        type=int,
        default=30,
        help="Maximum scored rulemaking signals to return (1-200).",
    )
    parser.add_argument(
        "--user-agent",
        type=str,
        default="",
        help="Optional descriptive User-Agent header.",
    )
    parser.add_argument(
        "--max-budget-usd",
        type=float,
        default=None,
        help="Optional finite PPE budget cap in USD.",
    )
    parser.add_argument(
        "--format",
        choices=("json", "markdown"),
        default="json",
        help="Stdout format for local CLI execution.",
    )
    parser.add_argument(
        "--output-json",
        type=str,
        default=None,
        help="Optional file path to write the full JSON report.",
    )
    parser.add_argument(
        "--output-md",
        type=str,
        default=None,
        help="Optional file path to write FEDERAL_REGISTER_BRIEF.md.",
    )
    parser.add_argument(
        "--mcp",
        action="store_true",
        help="Run as a JSON-RPC 2.0 stdio Model Context Protocol (MCP) server.",
    )
    parser.add_argument(
        "--mcp-http",
        action="store_true",
        help="Run as a Hosted JSON-RPC 2.0 HTTP MCP server (default 127.0.0.1:8080).",
    )
    parser.add_argument(
        "--http-host",
        type=str,
        default="127.0.0.1",
        help="Bind host for --mcp-http mode.",
    )
    parser.add_argument(
        "--http-port",
        type=int,
        default=8080,
        help="Bind port for --mcp-http mode.",
    )
    return parser


def _config_from_cli_args(args: argparse.Namespace) -> RadarConfig:
    raw: Dict[str, Any] = {
        "agencies": args.agencies,
        "document_types": args.types,
        "query": args.query,
        "keywords": args.keywords,
        "document_numbers": args.document_numbers,
        "cfr_title": args.cfr_title,
        "significant_only": args.significant_only,
        "open_comments_only": args.open_comments_only,
        "lookback_days": args.lookback_days,
        "enrich_details": not args.no_detail_enrich,
        "max_detail_lookups": args.max_detail_lookups,
        "max_pages": args.max_pages,
        "max_output_items": args.max_output_items,
        "user_agent": args.user_agent,
    }
    if args.max_budget_usd is not None:
        raw["max_budget_usd"] = args.max_budget_usd

    return RadarConfig.from_input(
        raw,
        env_max_charge_usd=os.environ.get("ACTOR_MAX_TOTAL_CHARGE_USD"),
        env_user_agent=os.environ.get("FEDERAL_REGISTER_USER_AGENT"),
    )


def run_cli(
    argv: Optional[Sequence[str]] = None,
    engine: Optional[RadarEngine] = None,
) -> int:
    """Execute the standalone CLI, stdio MCP server, or HTTP MCP server."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.mcp:
        return run_mcp_stdio(engine=engine)
    if args.mcp_http:
        return run_mcp_http(host=args.http_host, port=args.http_port, engine=engine)

    config = _config_from_cli_args(args)
    active_engine = engine or RadarEngine()
    result = active_engine.run(config)
    summary = result.to_summary_dict()

    if args.output_json:
        out_json = Path(args.output_json)
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(
            json.dumps(summary, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )

    if args.output_md:
        out_md = Path(args.output_md)
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(result.markdown_brief, encoding="utf-8")

    if args.format == "markdown":
        sys.stdout.write(result.markdown_brief)
    else:
        sys.stdout.write(json.dumps(summary, indent=2, ensure_ascii=True) + "\n")
    sys.stdout.flush()
    return 0


async def run_apify_actor() -> None:
    """Run inside the Apify platform runtime (Batch Actor or Standby Hosted MCP)."""
    from apify import Actor  # type: ignore[import-not-found]

    async with Actor:
        if os.environ.get("APIFY_META_ORIGIN", "").strip().upper() == "STANDBY":
            standby_port = int(os.environ.get("ACTOR_STANDBY_PORT", "8080"))
            Actor.log.info(
                f"Starting Federal Register Hosted MCP HTTP server on 0.0.0.0:{standby_port}"
            )
            await asyncio.to_thread(
                run_mcp_http, "0.0.0.0", standby_port, RadarEngine()
            )
            return

        raw_input = await Actor.get_input() or {}
        config = RadarConfig.from_input(
            raw_input,
            env_max_charge_usd=os.environ.get("ACTOR_MAX_TOTAL_CHARGE_USD"),
            env_user_agent=os.environ.get("FEDERAL_REGISTER_USER_AGENT"),
        )
        engine = RadarEngine()
        result = await asyncio.to_thread(engine.run, config)

        charge_fn = getattr(Actor, "charge", None)
        if callable(charge_fn):
            for event_name, count in result.billing.get("events", {}).items():
                if count > 0:
                    try:
                        await charge_fn(event_name=event_name, count=int(count))
                    except Exception as exc:  # pragma: no cover - platform SDK fallback
                        Actor.log.warning(
                            f"PPE charge warning for {event_name} x{count}: {exc}"
                        )

        if result.signals:
            await Actor.push_data([item.to_dict() for item in result.signals])

        await Actor.set_value("OUTPUT", result.to_summary_dict())
        await Actor.set_value(
            "FEDERAL_REGISTER_BRIEF.md",
            result.markdown_brief,
            content_type="text/markdown",
        )
        Actor.log.info(
            f"Completed Federal Register Radar run: scanned={result.total_scanned}, "
            f"returned={result.total_returned}, total_usd={result.billing.get('total_usd')}"
        )


def _should_use_apify_runtime(argv: Sequence[str]) -> bool:
    if argv:
        return False
    if os.environ.get("APIFY_IS_AT_HOME", "").strip().lower() in ("1", "true", "yes"):
        return True
    try:
        import apify  # noqa: F401  # type: ignore[import-not-found]
    except ImportError:
        return False
    return bool(os.environ.get("APIFY_DEFAULT_KEY_VALUE_STORE_ID"))


def main(argv: Optional[Sequence[str]] = None) -> int:
    effective_argv = list(sys.argv[1:] if argv is None else argv)
    if _should_use_apify_runtime(effective_argv):
        asyncio.run(run_apify_actor())
        return 0
    return run_cli(effective_argv)


if __name__ == "__main__":
    raise SystemExit(main())
