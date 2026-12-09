"""Unit tests for MCP stdio/HTTP servers, CLI outputs, and Apify/Glama/Pyproject schemas."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import threading
import unittest
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

from src.engine import RadarEngine
from src.main import run_cli
from src.mcp_server import FederalRegisterRadarMcpServer, make_mcp_http_server
from tests.test_sources_and_engine import (
    SAMPLE_AGENCIES,
    SAMPLE_DOC_DETAIL_23951,
    SAMPLE_DOC_SEARCH,
    _StubFetcher,
)

ROOT_DIR = Path(__file__).resolve().parent.parent


def _make_stub_engine() -> RadarEngine:
    fetcher = _StubFetcher(
        {
            "https://www.federalregister.gov/api/v1/agencies.json": SAMPLE_AGENCIES,
            "https://www.federalregister.gov/api/v1/documents/2026-23951.json": SAMPLE_DOC_DETAIL_23951,
            "https://www.federalregister.gov/api/v1/documents/2026-25042.json": SAMPLE_DOC_SEARCH["results"][1],
            "https://www.federalregister.gov/api/v1/documents.json": SAMPLE_DOC_SEARCH,
        }
    )
    return RadarEngine(
        fetcher=fetcher,
        now_fn=lambda: datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc),
    )


class TestMcpCliAndSchemas(unittest.TestCase):
    def test_mcp_stdio_lifecycle_tools_and_resources(self) -> None:
        server = FederalRegisterRadarMcpServer(engine=_make_stub_engine())
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "list_federal_register_sources", "arguments": {}},
            },
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "list_federal_register_agencies",
                    "arguments": {"search": "securities"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {
                    "name": "lookup_federal_register_document",
                    "arguments": {"document_number": "2026-23951"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {
                    "name": "search_federal_register",
                    "arguments": {"agencies": ["SEC"], "max_pages": 1},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 8,
                "method": "tools/call",
                "params": {
                    "name": "get_federal_register_brief",
                    "arguments": {"agencies": ["SEC"], "max_pages": 1},
                },
            },
            {"jsonrpc": "2.0", "id": 9, "method": "resources/list"},
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "resources/read",
                "params": {"uri": "federal-register-radar://pricing"},
            },
        ]

        stdin = io.StringIO("\n".join(json.dumps(r) for r in requests) + "\n")
        stdout = io.StringIO()
        server.serve_stdio(stdin=stdin, stdout=stdout)

        responses = [
            json.loads(line)
            for line in stdout.getvalue().splitlines()
            if line.strip()
        ]
        self.assertEqual(len(responses), 10)
        by_id: Dict[Any, Dict[str, Any]] = {r["id"]: r for r in responses}
        self.assertEqual(
            by_id[1]["result"]["serverInfo"]["name"],
            "federal-register-rulemaking-radar-mcp",
        )
        tool_names = [t["name"] for t in by_id[3]["result"]["tools"]]
        self.assertEqual(
            tool_names,
            [
                "search_federal_register",
                "lookup_federal_register_document",
                "list_federal_register_agencies",
                "get_federal_register_brief",
                "list_federal_register_sources",
            ],
        )
        self.assertEqual(
            by_id[5]["result"]["structuredContent"]["matched_count"], 1
        )
        self.assertEqual(
            by_id[6]["result"]["structuredContent"]["signal"]["document_number"],
            "2026-23951",
        )
        self.assertEqual(
            by_id[7]["result"]["structuredContent"]["total_returned"], 2
        )
        self.assertIn(
            "US Federal Register Rulemaking",
            by_id[8]["result"]["content"][0]["text"],
        )
        pricing_json = json.loads(by_id[10]["result"]["contents"][0]["text"])
        self.assertEqual(pricing_json["pricingModel"], "PAY_PER_EVENT")

    def test_mcp_http_server_health_and_rpc(self) -> None:
        httpd = make_mcp_http_server(
            host="127.0.0.1", port=0, engine=_make_stub_engine()
        )
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/health", timeout=5
            ) as resp:
                health = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(health["status"], "ok")
                self.assertEqual(
                    health["server"], "federal-register-rulemaking-radar-mcp"
                )

            req_body = json.dumps(
                {"jsonrpc": "2.0", "id": 11, "method": "tools/list"}
            ).encode("utf-8")
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/mcp",
                data=req_body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                rpc = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(len(rpc["result"]["tools"]), 5)
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=2)

    def test_cli_json_and_markdown_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = Path(tmpdir) / "out.json"
            md_path = Path(tmpdir) / "FEDERAL_REGISTER_BRIEF.md"
            captured = io.StringIO()
            with contextlib.redirect_stdout(captured):
                rc = run_cli(
                    [
                        "--agencies",
                        "SEC",
                        "--max-pages",
                        "1",
                        "--output-json",
                        str(json_path),
                        "--output-md",
                        str(md_path),
                    ],
                    engine=_make_stub_engine(),
                )
            self.assertEqual(rc, 0)
            out_data = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(out_data["total_returned"], 2)
            self.assertIn("2026-23951", md_path.read_text(encoding="utf-8"))

    def test_actor_schemas_ppe_and_packaging_files(self) -> None:
        actor_json = json.loads(
            (ROOT_DIR / ".actor" / "actor.json").read_text(encoding="utf-8")
        )
        self.assertEqual(actor_json["name"], "federal-register-rulemaking-radar-mcp")

        dataset_schema = json.loads(
            (ROOT_DIR / ".actor" / "dataset_schema.json").read_text(encoding="utf-8")
        )
        # Critical requirement for Apify Cloud Build
        self.assertEqual(dataset_schema["fields"], {})

        output_schema = json.loads(
            (ROOT_DIR / ".actor" / "output_schema.json").read_text(encoding="utf-8")
        )
        self.assertIn("FEDERAL_REGISTER_BRIEF.md", output_schema["properties"]["brief"]["template"])

        ppe = json.loads(
            (ROOT_DIR / ".actor" / "pay_per_event_plan.json").read_text(
                encoding="utf-8"
            )
        )
        prices = {e["eventName"]: e["priceUsd"] for e in ppe["events"]}
        self.assertEqual(
            prices,
            {
                "actor-start": 0.005,
                "federal-register-query": 0.01,
                "document-detail-lookup": 0.005,
                "rulemaking-signal-emitted": 0.003,
            },
        )

        glama = json.loads((ROOT_DIR / "glama.json").read_text(encoding="utf-8"))
        self.assertEqual(glama["maintainers"], ["allengoldon"])

        pyproject = (ROOT_DIR / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('federal-register-rulemaking-radar-mcp = "src.main:main"', pyproject)
        self.assertTrue((ROOT_DIR / "Dockerfile").is_file())
        self.assertTrue((ROOT_DIR / "README.md").is_file())


if __name__ == "__main__":
    unittest.main()
