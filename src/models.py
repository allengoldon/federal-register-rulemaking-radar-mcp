"""Data models, input normalization, Zero-PII scrubbers, and Federal Register helpers."""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

DEFAULT_USER_AGENT: str = (
    "DevPulseLabs federal-register-rulemaking-radar-mcp/0.1.0 support@devpulselabs.org"
)

SUPPORTED_DOCUMENT_TYPES: Tuple[str, ...] = (
    "RULE",
    "PRORULE",
    "NOTICE",
    "PRESDOCU",
)

DEFAULT_DOCUMENT_TYPES: Tuple[str, ...] = (
    "RULE",
    "PRORULE",
    "PRESDOCU",
)

DOCUMENT_TYPE_LABELS: Dict[str, str] = {
    "RULE": "Rule",
    "PRORULE": "Proposed Rule",
    "NOTICE": "Notice",
    "PRESDOCU": "Presidential Document",
}

API_TYPE_TO_CODE: Dict[str, str] = {
    "RULE": "RULE",
    "FINAL RULE": "RULE",
    "FINAL RULES": "RULE",
    "RULES": "RULE",
    "PRORULE": "PRORULE",
    "PROPOSED RULE": "PRORULE",
    "PROPOSED RULES": "PRORULE",
    "NOTICE": "NOTICE",
    "NOTICES": "NOTICE",
    "PRESDOCU": "PRESDOCU",
    "PRESIDENTIAL DOCUMENT": "PRESDOCU",
    "PRESIDENTIAL DOCUMENTS": "PRESDOCU",
    "EXECUTIVE ORDER": "PRESDOCU",
    "EXECUTIVE ORDERS": "PRESDOCU",
    "EO": "PRESDOCU",
}

FLAGSHIP_AGENCIES: Dict[str, Tuple[str, str]] = {
    "SEC": ("securities-and-exchange-commission", "Securities and Exchange Commission"),
    "FDA": ("food-and-drug-administration", "Food and Drug Administration"),
    "FTC": ("federal-trade-commission", "Federal Trade Commission"),
    "EPA": ("environmental-protection-agency", "Environmental Protection Agency"),
    "TREAS": ("treasury-department", "Treasury Department"),
    "TREASURY": ("treasury-department", "Treasury Department"),
    "OFAC": ("foreign-assets-control-office", "Foreign Assets Control Office"),
    "FCC": ("federal-communications-commission", "Federal Communications Commission"),
    "CMS": ("centers-for-medicare-medicaid-services", "Centers for Medicare & Medicaid Services"),
    "EOP": ("executive-office-of-the-president", "Executive Office of the President"),
}

SLUG_TO_SHORT_NAME: Dict[str, str] = {
    "securities-and-exchange-commission": "SEC",
    "food-and-drug-administration": "FDA",
    "federal-trade-commission": "FTC",
    "environmental-protection-agency": "EPA",
    "treasury-department": "TREAS",
    "foreign-assets-control-office": "OFAC",
    "federal-communications-commission": "FCC",
    "centers-for-medicare-medicaid-services": "CMS",
    "executive-office-of-the-president": "EOP",
}

SOURCE_LABELS: Dict[str, str] = {
    "documents": "US Federal Register Documents Search API (www.federalregister.gov/api/v1/documents.json)",
    "document_detail": "US Federal Register Document Detail API (www.federalregister.gov/api/v1/documents/{document_number}.json)",
    "agencies": "US Federal Register Official Agencies Directory (www.federalregister.gov/api/v1/agencies.json)",
}

SUPPORTED_ORDERS: Tuple[str, ...] = ("newest", "oldest", "relevant")

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b")
_HONORIFIC_NAME_RE = re.compile(
    r"\b(?:Mr\.|Mrs\.|Ms\.|Dr\.)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}\b"
)
_ZIP_PLUS4_RE = re.compile(r"\b\d{5}-\d{4}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_DOC_NUM_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{2,40}$")


def sanitize_user_agent(raw: Optional[str]) -> str:
    """Return a clean descriptive User-Agent string with control chars stripped."""
    if not raw or not isinstance(raw, str):
        return DEFAULT_USER_AGENT
    no_ctrl = "".join(ch if ord(ch) >= 32 else " " for ch in raw)
    cleaned = " ".join(no_ctrl.split()).strip()
    if len(cleaned) < 5:
        return DEFAULT_USER_AGENT
    return cleaned


def normalize_document_type(value: Any) -> str:
    """Normalize a Federal Register document type into RULE/PRORULE/NOTICE/PRESDOCU."""
    text = " ".join(str(value or "").strip().upper().split())
    if not text:
        return ""
    return API_TYPE_TO_CODE.get(text, "")


def normalize_document_number(value: Any) -> str:
    """Validate and normalize a Federal Register document number (e.g., 2026-23951)."""
    text = str(value or "").strip()
    if not text:
        return ""
    if not _DOC_NUM_RE.match(text):
        return ""
    return text


def scrub_pii_text(value: Any, max_len: int = 1200) -> str:
    """Strip emails, phone numbers, SSNs, ZIP+4 codes, and honorific names."""
    if value is None:
        return ""
    text = " ".join(str(value).split()).strip()
    if not text:
        return ""
    text = _EMAIL_RE.sub("[REDACTED-EMAIL]", text)
    text = _PHONE_RE.sub("[REDACTED-PHONE]", text)
    text = _SSN_RE.sub("[REDACTED-ID]", text)
    text = _ZIP_PLUS4_RE.sub("[REDACTED-POSTAL]", text)
    text = _HONORIFIC_NAME_RE.sub("[REGULATORY-CONTACT]", text)
    if len(text) > max_len:
        return text[: max_len - 3].rstrip() + "..."
    return text


def _clean_string_list(value: Any) -> Tuple[str, ...]:
    """Normalize a list or comma-separated string into unique stripped strings."""
    if value is None:
        return ()
    items: Iterable[Any]
    if isinstance(value, str):
        items = value.split(",")
    elif isinstance(value, (list, tuple, set)):
        items = value
    else:
        return ()
    seen = set()
    cleaned: List[str] = []
    for raw in items:
        text = str(raw).strip()
        if not text:
            continue
        key = text.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(text)
    return tuple(cleaned)


def _clamp_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _parse_bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "y", "on"):
        return True
    if text in ("0", "false", "no", "n", "off"):
        return False
    return default


def parse_optional_budget_usd(value: Any) -> Optional[float]:
    """Parse an optional USD budget cap safely, guarding non-finite values."""
    if value is None or value == "":
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(numeric) or numeric <= 0.0:
        return None
    return numeric


def format_cfr_citations(cfr_references: Any) -> Tuple[List[Dict[str, Any]], str]:
    """Normalize CFR references list into clean dicts + readable citation string."""
    if not isinstance(cfr_references, list):
        return [], ""
    normalized: List[Dict[str, Any]] = []
    labels: List[str] = []
    seen = set()
    for ref in cfr_references:
        if not isinstance(ref, Mapping):
            continue
        title = ref.get("title")
        part = ref.get("part")
        chapter = ref.get("chapter")
        citation_url = ref.get("citation_url")
        if title is None and part is None:
            continue
        entry: Dict[str, Any] = {
            "title": int(title) if str(title or "").isdigit() else title,
            "part": str(part).strip() if part is not None else "",
            "chapter": str(chapter).strip() if chapter is not None else "",
            "citation_url": str(citation_url).strip() if citation_url else "",
        }
        if entry["title"] is not None and entry["part"]:
            label = f"{entry['title']} CFR {entry['part']}"
        elif entry["title"] is not None:
            label = f"{entry['title']} CFR"
        else:
            label = f"CFR {entry['part']}"
        if label not in seen:
            seen.add(label)
            labels.append(label)
            normalized.append(entry)
    return normalized, ", ".join(labels)


@dataclass
class RadarConfig:
    """Normalized configuration for Apify Actor, CLI, and MCP server execution."""

    agencies: Tuple[str, ...] = ()
    document_types: Tuple[str, ...] = DEFAULT_DOCUMENT_TYPES
    query: str = ""
    keywords: Tuple[str, ...] = ()
    document_numbers: Tuple[str, ...] = ()
    cfr_title: Optional[int] = None
    significant_only: bool = False
    open_comments_only: bool = False
    lookback_days: int = 30
    enrich_details: bool = True
    max_detail_lookups: int = 5
    max_pages: int = 2
    max_output_items: int = 30
    order: str = "newest"
    user_agent: str = DEFAULT_USER_AGENT
    max_budget_usd: Optional[float] = None

    @property
    def search_terms(self) -> Tuple[str, ...]:
        seen = set()
        terms: List[str] = []
        for raw in (self.query, *self.keywords):
            t = raw.strip()
            if t and t.lower() not in seen:
                seen.add(t.lower())
                terms.append(t)
        return tuple(terms)

    @classmethod
    def from_input(
        cls,
        raw: Optional[Mapping[str, Any]],
        env_max_charge_usd: Optional[str] = None,
        env_user_agent: Optional[str] = None,
    ) -> "RadarConfig":
        data = dict(raw or {})

        raw_agencies = _clean_string_list(data.get("agencies"))
        single_agency = str(data.get("agency") or "").strip()
        agencies_list: List[str] = []
        seen_ag = set()
        for ag in ([single_agency] if single_agency else []) + list(raw_agencies):
            cleaned_ag = ag.strip()
            if cleaned_ag and cleaned_ag.lower() not in seen_ag:
                seen_ag.add(cleaned_ag.lower())
                agencies_list.append(cleaned_ag)

        raw_types = _clean_string_list(
            data.get("documentTypes", data.get("document_types", data.get("types")))
        )
        types_clean: List[str] = []
        seen_types = set()
        for dt in raw_types:
            ndt = normalize_document_type(dt)
            if ndt and ndt not in seen_types:
                seen_types.add(ndt)
                types_clean.append(ndt)
        document_types = tuple(types_clean) if types_clean else DEFAULT_DOCUMENT_TYPES

        query = str(data.get("query") or "").strip()
        keywords = _clean_string_list(data.get("keywords"))

        raw_doc_nums = _clean_string_list(
            data.get("documentNumbers", data.get("document_numbers"))
        )
        single_doc_num = normalize_document_number(
            data.get("documentNumber", data.get("document_number"))
        )
        doc_num_list: List[str] = []
        seen_dns = set()
        for dn in ([single_doc_num] if single_doc_num else []) + [
            normalize_document_number(x) for x in raw_doc_nums
        ]:
            if dn and dn.upper() not in seen_dns:
                seen_dns.add(dn.upper())
                doc_num_list.append(dn)

        raw_cfr = data.get("cfrTitle", data.get("cfr_title"))
        cfr_title: Optional[int] = None
        if raw_cfr is not None and raw_cfr != "":
            cfr_parsed = _clamp_int(raw_cfr, 0, 0, 50)
            if 1 <= cfr_parsed <= 50:
                cfr_title = cfr_parsed

        significant_only = _parse_bool(
            data.get("significantOnly", data.get("significant_only")),
            False,
        )
        open_comments_only = _parse_bool(
            data.get("openCommentsOnly", data.get("open_comments_only")),
            False,
        )
        lookback_days = _clamp_int(
            data.get("lookbackDays", data.get("lookback_days")), 30, 0, 3650
        )
        enrich_details = _parse_bool(
            data.get("enrichDetails", data.get("enrich_details")),
            True,
        )
        max_detail_lookups = _clamp_int(
            data.get("maxDetailLookups", data.get("max_detail_lookups")), 5, 0, 25
        )
        max_pages = _clamp_int(
            data.get("maxPages", data.get("max_pages")), 2, 1, 5
        )
        max_output_items = _clamp_int(
            data.get("maxOutputItems", data.get("max_output_items")), 30, 1, 200
        )

        raw_order = str(data.get("order") or "newest").strip().lower()
        order = raw_order if raw_order in SUPPORTED_ORDERS else "newest"

        ua_raw = (
            data.get("userAgent")
            or data.get("user_agent")
            or env_user_agent
            or DEFAULT_USER_AGENT
        )
        user_agent = sanitize_user_agent(str(ua_raw))

        budget_usd = parse_optional_budget_usd(
            data.get("maxBudgetUsd", data.get("max_budget_usd"))
        )
        if budget_usd is None:
            cents = data.get("maxBudgetCents", data.get("max_budget_cents"))
            if cents is not None and cents != "":
                try:
                    cents_val = float(cents)
                    if math.isfinite(cents_val) and cents_val > 0:
                        budget_usd = cents_val / 100.0
                except (TypeError, ValueError):
                    pass
        if budget_usd is None and env_max_charge_usd is not None:
            budget_usd = parse_optional_budget_usd(env_max_charge_usd)

        return cls(
            agencies=tuple(agencies_list),
            document_types=document_types,
            query=query,
            keywords=keywords,
            document_numbers=tuple(doc_num_list),
            cfr_title=cfr_title,
            significant_only=significant_only,
            open_comments_only=open_comments_only,
            lookback_days=lookback_days,
            enrich_details=enrich_details,
            max_detail_lookups=max_detail_lookups,
            max_pages=max_pages,
            max_output_items=max_output_items,
            order=order,
            user_agent=user_agent,
            max_budget_usd=budget_usd,
        )


@dataclass
class AgencyInfo:
    """Normalized official US Federal Register agency metadata."""

    id: Optional[int]
    slug: str
    short_name: str
    name: str
    parent_id: Optional[int] = None
    url: str = ""
    json_url: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RulemakingSignal:
    """Normalized, Zero-PII, urgency-scored US Federal Register signal."""

    signal_id: str
    document_number: str
    document_type: str
    document_type_code: str
    title: str
    publication_date: str
    subtype: str = ""
    executive_order_number: str = ""
    presidential_document_number: str = ""
    abstract: str = ""
    action: str = ""
    dates_text: str = ""
    signing_date: str = ""
    effective_on: str = ""
    comments_close_on: str = ""
    days_until_comments_close: Optional[int] = None
    days_until_effective: Optional[int] = None
    deadline_status: str = "published"
    citation: str = ""
    cfr_references: List[Dict[str, Any]] = field(default_factory=list)
    cfr_citations_summary: str = ""
    docket_ids: List[str] = field(default_factory=list)
    docket_ids_summary: str = ""
    regulation_id_numbers: List[str] = field(default_factory=list)
    agencies: List[Dict[str, str]] = field(default_factory=list)
    agency_slugs: List[str] = field(default_factory=list)
    agency_names_summary: str = ""
    topics: List[str] = field(default_factory=list)
    significant: bool = False
    urgency_score: float = 0.0
    relevance_match_score: float = 0.0
    priority_score: float = 0.0
    urgency_tier: str = "low"
    matched_keywords: List[str] = field(default_factory=list)
    detail_enriched: bool = False
    html_url: str = ""
    pdf_url: str = ""
    comment_url: str = ""
    regulations_dot_gov_url: str = ""
    body_html_url: str = ""
    json_url: str = ""
    zero_pii_verified: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RadarRunResult:
    """Structured output returned across Apify Dataset/KV, CLI, and MCP tools."""

    run_timestamp: str
    query_summary: Dict[str, Any]
    total_scanned: int
    total_returned: int
    resolved_agencies: List[Dict[str, Any]]
    signals: List[RulemakingSignal]
    billing: Dict[str, Any]
    markdown_brief: str
    warnings: List[str] = field(default_factory=list)

    def to_summary_dict(self) -> Dict[str, Any]:
        return {
            "run_timestamp": self.run_timestamp,
            "query_summary": self.query_summary,
            "total_scanned": self.total_scanned,
            "total_returned": self.total_returned,
            "resolved_agencies": self.resolved_agencies,
            "billing": self.billing,
            "warnings": self.warnings,
            "signals": [item.to_dict() for item in self.signals],
        }
