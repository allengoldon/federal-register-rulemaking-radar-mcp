"""Hosted HTTP and JSON-RPC 2.0 stdio MCP Server for US Federal Register Rulemaking Radar."""

from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, IO, List, Mapping, Optional

from src import __version__
from src.engine import RadarEngine
from src.models import RadarConfig, parse_optional_budget_usd
from src.sources import get_supported_sources_catalog

MCP_PROTOCOL_VERSION: str = "2024-11-05"
PACKAGE_ROOT: Path = Path(__file__).resolve().parent.parent


def _load_pricing_plan() -> Dict[str, Any]:
    plan_path = PACKAGE_ROOT / ".actor" / "pay_per_event_plan.json"
    if plan_path.is_file():
        return json.loads(plan_path.read_text(encoding="utf-8"))
    return {"pricingModel": "PAY_PER_EVENT", "events": []}


TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "search_federal_register",
        "description": (
            "Query official unauthenticated US Federal Register JSON APIs "
            "(www.federalregister.gov/api/v1/documents.json, /documents/{document_number}.json, "
            "/agencies.json) for Final Rules, Proposed Rules, Notices, and Presidential Executive "
            "Orders across agencies (SEC, FDA, FTC, EPA, OFAC, Treasury, FCC, CMS, EOP) with "
            "0-100 Regulatory Urgency & Comment Deadline scoring, CFR citations, and docket IDs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "agencies": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Agency acronyms or official slugs (e.g., ['SEC', 'FDA', 'FTC', 'EPA', 'OFAC', 'FCC', 'CMS']).",
                },
                "document_types": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Subset of ['RULE', 'PRORULE', 'NOTICE', 'PRESDOCU'].",
                },
                "query": {
                    "type": "string",
                    "description": "Full-text search query executed via conditions[term].",
                    "default": "",
                },
                "keywords": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Additional relevance keywords for scoring.",
                },
                "cfr_title": {
                    "type": "integer",
                    "description": "Optional Code of Federal Regulations title filter (1-50, e.g., 17, 21, 40, 47).",
                },
                "significant_only": {
                    "type": "boolean",
                    "description": "Filter for EO 12866 economically/policy significant actions only.",
                    "default": False,
                },
                "open_comments_only": {
                    "type": "boolean",
                    "description": "Filter for documents with active public comment deadlines on or after today.",
                    "default": False,
                },
                "lookback_days": {
                    "type": "integer",
                    "description": "Publication lookback window in days (0 disables lower bound).",
                    "default": 30,
                },
                "enrich_details": {
                    "type": "boolean",
                    "description": "Enrich top signals with /api/v1/documents/{document_number}.json.",
                    "default": True,
                },
                "max_detail_lookups": {
                    "type": "integer",
                    "description": "Maximum detail lookups per run (0-25).",
                    "default": 5,
                },
                "max_pages": {
                    "type": "integer",
                    "description": "Maximum documents.json pages (1-5).",
                    "default": 2,
                },
                "max_output_items": {
                    "type": "integer",
                    "description": "Maximum scored rulemaking signals returned (1-200).",
                    "default": 30,
                },
                "max_budget_usd": {
                    "type": "number",
                    "description": "Optional finite PPE budget cap in USD.",
                },
            },
        },
    },
    {
        "name": "lookup_federal_register_document",
        "description": (
            "Fetch full official Zero-PII regulatory metadata for a specific Federal Register "
            "document number via https://www.federalregister.gov/api/v1/documents/{document_number}.json, "
            "returning 0-100 Regulatory Urgency & Comment Deadline scores, CFR citations, docket IDs, "
            "RINs, comment deadlines, effective dates, and executive order numbers."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_number": {
                    "type": "string",
                    "description": "Federal Register document number (e.g., '2026-23951' or '2026-25042').",
                },
                "max_budget_usd": {
                    "type": "number",
                    "description": "Optional finite PPE budget cap in USD.",
                },
            },
            "required": ["document_number"],
        },
    },
    {
        "name": "list_federal_register_agencies",
        "description": (
            "Query the official US Federal Register agencies directory "
            "(www.federalregister.gov/api/v1/agencies.json) to discover exact agency slugs, "
            "short names, and parent agency IDs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "search": {
                    "type": "string",
                    "description": "Optional filter keyword or acronym (e.g., 'securities', 'FDA', 'treasury').",
                    "default": "",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum agency entries to return (1-500).",
                    "default": 50,
                },
                "max_budget_usd": {
                    "type": "number",
                    "description": "Optional finite PPE budget cap in USD.",
                },
            },
        },
    },
    {
        "name": "get_federal_register_brief",
        "description": (
            "Generate FEDERAL_REGISTER_BRIEF.md executive Markdown brief highlighting open "
            "comment deadlines, imminent effective dates, Presidential Executive Orders, and "
            "prioritized agency rulemakings."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "agencies": {"type": "array", "items": {"type": "string"}},
                "document_types": {"type": "array", "items": {"type": "string"}},
                "query": {"type": "string", "default": ""},
                "cfr_title": {"type": "integer"},
                "significant_only": {"type": "boolean", "default": False},
                "open_comments_only": {"type": "boolean", "default": False},
                "lookback_days": {"type": "integer", "default": 30},
                "max_output_items": {"type": "integer", "default": 15},
            },
        },
    },
    {
        "name": "list_federal_register_sources",
        "description": (
            "List official federalregister.gov JSON API endpoints, supported document types, "
            "flagship regulatory agencies, DNS-pinned SSRF/Zero-PII compliance controls, and "
            "DevPulse Labs ecosystem links."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]


RESOURCE_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "uri": "federal-register-radar://sources",
        "name": "Official Federal Register Endpoints & Compliance",
        "description": "Allowlisted federalregister.gov JSON APIs, flagship agencies, Zero-PII/SSRF controls.",
        "mimeType": "application/json",
    },
    {
        "uri": "federal-register-radar://pricing",
        "name": "Pay-Per-Event Pricing Plan",
        "description": "Apify Pay-Per-Event (PPE) event definitions and USD rates.",
        "mimeType": "application/json",
    },
]


class FederalRegisterRadarMcpServer:
    """Stateless JSON-RPC 2.0 MCP Server wrapping RadarEngine (stdio + HTTP)."""

    def __init__(self, engine: Optional[RadarEngine] = None) -> None:
        self._engine = engine or RadarEngine()

    def handle_request(self, request: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
        if not isinstance(request, Mapping):
            return self._error(None, -32600, "Invalid Request: expected JSON object.")

        req_id = request.get("id")
        method = request.get("method")
        params = request.get("params") if isinstance(request.get("params"), Mapping) else {}

        if not isinstance(method, str) or not method:
            return self._error(req_id, -32600, "Invalid Request: missing method.")

        if method.startswith("notifications/"):
            return None

        if method == "initialize":
            return self._result(
                req_id,
                {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                    },
                    "serverInfo": {
                        "name": "federal-register-rulemaking-radar-mcp",
                        "version": __version__,
                    },
                },
            )

        if method == "ping":
            return self._result(req_id, {})

        if method == "tools/list":
            return self._result(req_id, {"tools": TOOL_DEFINITIONS})

        if method == "tools/call":
            return self._handle_tool_call(req_id, params)

        if method == "resources/list":
            return self._result(req_id, {"resources": RESOURCE_DEFINITIONS})

        if method == "resources/read":
            return self._handle_resource_read(req_id, params)

        return self._error(req_id, -32601, f"Method not found: {method}")

    def _handle_tool_call(
        self, req_id: Any, params: Mapping[str, Any]
    ) -> Dict[str, Any]:
        tool_name = str(params.get("name") or "").strip()
        arguments = params.get("arguments")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, Mapping):
            return self._error(req_id, -32602, "Tool arguments must be a JSON object.")

        if tool_name == "list_federal_register_sources":
            payload = get_supported_sources_catalog()
            return self._tool_ok(req_id, payload)

        if tool_name == "search_federal_register":
            config = RadarConfig.from_input(
                arguments,
                env_user_agent=os.environ.get("FEDERAL_REGISTER_USER_AGENT"),
            )
            result = self._engine.run(config)
            return self._tool_ok(req_id, result.to_summary_dict())

        if tool_name == "lookup_federal_register_document":
            doc_num = str(
                arguments.get("document_number")
                or arguments.get("documentNumber")
                or ""
            ).strip()
            if not doc_num:
                return self._error(
                    req_id, -32602, "Missing required argument: document_number."
                )
            budget_usd = parse_optional_budget_usd(
                arguments.get("max_budget_usd", arguments.get("maxBudgetUsd"))
            )
            user_agent = str(
                arguments.get("user_agent")
                or arguments.get("userAgent")
                or os.environ.get("FEDERAL_REGISTER_USER_AGENT")
                or ""
            ).strip()
            try:
                detail = self._engine.lookup_document(
                    document_number=doc_num,
                    max_budget_usd=budget_usd,
                    user_agent=user_agent,
                )
            except Exception as exc:
                return self._result(
                    req_id,
                    {
                        "content": [
                            {
                                "type": "text",
                                "text": f"Error looking up document '{doc_num}': {exc}",
                            }
                        ],
                        "isError": True,
                    },
                )
            return self._tool_ok(req_id, detail)

        if tool_name == "list_federal_register_agencies":
            search = str(arguments.get("search") or "").strip()
            max_results = int(arguments.get("max_results", 50) or 50)
            budget_usd = parse_optional_budget_usd(
                arguments.get("max_budget_usd", arguments.get("maxBudgetUsd"))
            )
            user_agent = str(
                arguments.get("user_agent")
                or arguments.get("userAgent")
                or os.environ.get("FEDERAL_REGISTER_USER_AGENT")
                or ""
            ).strip()
            payload = self._engine.list_agencies(
                search=search,
                max_results=max_results,
                max_budget_usd=budget_usd,
                user_agent=user_agent,
            )
            return self._tool_ok(req_id, payload)

        if tool_name == "get_federal_register_brief":
            config = RadarConfig.from_input(
                arguments,
                env_user_agent=os.environ.get("FEDERAL_REGISTER_USER_AGENT"),
            )
            result = self._engine.run(config)
            return self._result(
                req_id,
                {
                    "content": [{"type": "text", "text": result.markdown_brief}],
                    "structuredContent": {
                        "run_timestamp": result.run_timestamp,
                        "total_returned": result.total_returned,
                        "billing": result.billing,
                        "markdown_brief": result.markdown_brief,
                    },
                    "isError": False,
                },
            )

        return self._error(req_id, -32602, f"Unknown tool: {tool_name}")

    def _tool_ok(self, req_id: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._result(
            req_id,
            {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(payload, indent=2, ensure_ascii=True),
                    }
                ],
                "structuredContent": payload,
                "isError": False,
            },
        )

    def _handle_resource_read(
        self, req_id: Any, params: Mapping[str, Any]
    ) -> Dict[str, Any]:
        uri = str(params.get("uri") or "").strip()
        if uri == "federal-register-radar://sources":
            text = json.dumps(
                get_supported_sources_catalog(), indent=2, ensure_ascii=True
            )
            return self._result(
                req_id,
                {
                    "contents": [
                        {"uri": uri, "mimeType": "application/json", "text": text}
                    ]
                },
            )
        if uri == "federal-register-radar://pricing":
            text = json.dumps(_load_pricing_plan(), indent=2, ensure_ascii=True)
            return self._result(
                req_id,
                {
                    "contents": [
                        {"uri": uri, "mimeType": "application/json", "text": text}
                    ]
                },
            )
        return self._error(req_id, -32602, f"Unknown resource URI: {uri}")

    def serve_stdio(
        self,
        stdin: Optional[IO[str]] = None,
        stdout: Optional[IO[str]] = None,
    ) -> None:
        in_stream = stdin or sys.stdin
        out_stream = stdout or sys.stdout

        for raw_line in in_stream:
            line = raw_line.strip()
            if not line:
                continue
            try:
                request = json.loads(line)
            except json.JSONDecodeError as exc:
                resp = self._error(None, -32700, f"Parse error: {exc}")
                out_stream.write(json.dumps(resp, ensure_ascii=True) + "\n")
                out_stream.flush()
                continue

            response = self.handle_request(request)
            if response is not None:
                out_stream.write(json.dumps(response, ensure_ascii=True) + "\n")
                out_stream.flush()

    @staticmethod
    def _result(req_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _error(req_id: Any, code: int, message: str) -> Dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": code, "message": message},
        }


def make_mcp_http_server(
    host: str = "127.0.0.1",
    port: int = 8080,
    engine: Optional[RadarEngine] = None,
) -> ThreadingHTTPServer:
    """Create a Hosted/Streamable JSON-RPC 2.0 HTTP server wrapping FederalRegisterRadarMcpServer."""
    mcp = FederalRegisterRadarMcpServer(engine=engine)

    class _McpHttpHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status: int, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            if self.path in ("/", "/health", "/healthz"):
                self._send_json(
                    200,
                    {
                        "status": "ok",
                        "server": "federal-register-rulemaking-radar-mcp",
                        "version": __version__,
                        "mcp_endpoint": "/mcp",
                    },
                )
                return
            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            if self.path not in ("/mcp", "/"):
                self._send_json(404, {"error": "Not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(400, {"error": "Invalid Content-Length"})
                return
            if length <= 0 or length > 1_048_576:
                self._send_json(400, {"error": "Invalid request body size"})
                return
            raw = self.rfile.read(length)
            try:
                req_obj = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                self._send_json(
                    400,
                    {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32700, "message": f"Parse error: {exc}"},
                    },
                )
                return
            resp = mcp.handle_request(req_obj)
            if resp is None:
                self.send_response(204)
                self.end_headers()
                return
            self._send_json(200, resp)

    return ThreadingHTTPServer((host, port), _McpHttpHandler)


def run_mcp_stdio(engine: Optional[RadarEngine] = None) -> int:
    server = FederalRegisterRadarMcpServer(engine=engine)
    server.serve_stdio()
    return 0


def run_mcp_http(
    host: str = "127.0.0.1",
    port: int = 8080,
    engine: Optional[RadarEngine] = None,
) -> int:
    httpd = make_mcp_http_server(host=host, port=port, engine=engine)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0
