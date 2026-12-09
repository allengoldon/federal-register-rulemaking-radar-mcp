"""Official US Federal Register JSON API adapters and Zero-PII normalizers."""

from __future__ import annotations

import urllib.parse
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from src.models import (
    AgencyInfo,
    DOCUMENT_TYPE_LABELS,
    FLAGSHIP_AGENCIES,
    SLUG_TO_SHORT_NAME,
    SOURCE_LABELS,
    SUPPORTED_DOCUMENT_TYPES,
    format_cfr_citations,
    normalize_document_number,
    normalize_document_type,
    scrub_pii_text,
)

DOCUMENTS_API_URL: str = "https://www.federalregister.gov/api/v1/documents.json"
DOCUMENT_DETAIL_URL_TEMPLATE: str = (
    "https://www.federalregister.gov/api/v1/documents/{document_number}.json"
)
AGENCIES_API_URL: str = "https://www.federalregister.gov/api/v1/agencies.json"

DOCUMENT_FIELDS: Tuple[str, ...] = (
    "document_number",
    "title",
    "type",
    "subtype",
    "presidential_document_number",
    "executive_order_number",
    "publication_date",
    "signing_date",
    "effective_on",
    "comments_close_on",
    "dates",
    "citation",
    "cfr_references",
    "docket_ids",
    "regulation_id_numbers",
    "significant",
    "action",
    "comment_url",
    "regulations_dot_gov_url",
    "agencies",
    "abstract",
    "topics",
    "html_url",
    "pdf_url",
    "body_html_url",
    "json_url",
)


def build_documents_search_url(
    document_types: Sequence[str] = (),
    agency_slugs: Sequence[str] = (),
    query: str = "",
    publication_date_gte: Optional[str] = None,
    publication_date_lte: Optional[str] = None,
    comment_date_gte: Optional[str] = None,
    cfr_title: Optional[int] = None,
    significant_only: bool = False,
    order: str = "newest",
    per_page: int = 25,
    page: int = 1,
) -> str:
    """Build an official www.federalregister.gov/api/v1/documents.json query URL."""
    params: List[Tuple[str, str]] = [
        ("per_page", str(max(1, min(100, int(per_page))))),
        ("page", str(max(1, int(page)))),
        ("order", order if order in ("newest", "oldest", "relevant") else "newest"),
    ]
    if query.strip():
        params.append(("conditions[term]", query.strip()))
    for doc_type in document_types:
        code = normalize_document_type(doc_type)
        if code:
            params.append(("conditions[type][]", code))
    for slug in agency_slugs:
        cleaned = str(slug or "").strip().lower()
        if cleaned:
            params.append(("conditions[agencies][]", cleaned))
    if publication_date_gte:
        params.append(("conditions[publication_date][gte]", publication_date_gte))
    if publication_date_lte:
        params.append(("conditions[publication_date][lte]", publication_date_lte))
    if comment_date_gte:
        params.append(("conditions[comment_date][gte]", comment_date_gte))
    if cfr_title is not None and 1 <= int(cfr_title) <= 50:
        params.append(("conditions[cfr][title]", str(int(cfr_title))))
    if significant_only:
        params.append(("conditions[significant]", "1"))
    for field_name in DOCUMENT_FIELDS:
        params.append(("fields[]", field_name))

    return f"{DOCUMENTS_API_URL}?{urllib.parse.urlencode(params)}"


def build_document_detail_url(document_number: str) -> str:
    """Build official /api/v1/documents/{document_number}.json URL."""
    normalized = normalize_document_number(document_number)
    if not normalized:
        raise ValueError(f"Invalid Federal Register document_number: {document_number!r}")
    return DOCUMENT_DETAIL_URL_TEMPLATE.format(
        document_number=urllib.parse.quote(normalized, safe="-")
    )


def parse_agencies_payload(payload: Any) -> List[AgencyInfo]:
    """Normalize /api/v1/agencies.json list into Zero-PII AgencyInfo items."""
    if not isinstance(payload, list):
        return []
    agencies: List[AgencyInfo] = []
    seen_slugs = set()
    for item in payload:
        if not isinstance(item, Mapping):
            continue
        slug = str(item.get("slug") or "").strip().lower()
        name = scrub_pii_text(item.get("name"), max_len=240)
        if not slug or not name or slug in seen_slugs:
            continue
        seen_slugs.add(slug)
        short_name = str(item.get("short_name") or "").strip().upper()
        if not short_name:
            short_name = SLUG_TO_SHORT_NAME.get(slug, "")
        raw_id = item.get("id")
        agency_id = int(raw_id) if isinstance(raw_id, int) else None
        raw_parent = item.get("parent_id")
        parent_id = int(raw_parent) if isinstance(raw_parent, int) else None
        agencies.append(
            AgencyInfo(
                id=agency_id,
                slug=slug,
                short_name=short_name,
                name=name,
                parent_id=parent_id,
                url=str(item.get("url") or item.get("agency_url") or "").strip(),
                json_url=str(item.get("json_url") or "").strip(),
            )
        )
    return agencies


def resolve_agency_tokens(
    requested: Sequence[str],
    directory: Sequence[AgencyInfo] = (),
) -> Tuple[List[Dict[str, str]], List[str]]:
    """Resolve agency acronyms, names, or slugs into official Federal Register slugs."""
    by_slug: Dict[str, AgencyInfo] = {ag.slug.lower(): ag for ag in directory}
    by_short: Dict[str, AgencyInfo] = {}
    by_name: Dict[str, AgencyInfo] = {}
    for ag in directory:
        if ag.short_name:
            by_short.setdefault(ag.short_name.upper(), ag)
        by_name.setdefault(ag.name.lower(), ag)

    resolved: List[Dict[str, str]] = []
    warnings: List[str] = []
    seen_slugs = set()

    for raw in requested:
        token = str(raw or "").strip()
        if not token:
            continue
        upper = token.upper()
        lower = token.lower()

        slug = ""
        name = ""
        short_name = ""

        if upper in FLAGSHIP_AGENCIES:
            slug, name = FLAGSHIP_AGENCIES[upper]
            short_name = "TREAS" if upper == "TREASURY" else upper
            if slug in by_slug:
                name = by_slug[slug].name
        elif lower in by_slug:
            ag = by_slug[lower]
            slug = ag.slug
            name = ag.name
            short_name = ag.short_name
        elif upper in by_short:
            ag = by_short[upper]
            slug = ag.slug
            name = ag.name
            short_name = ag.short_name
        elif lower in by_name:
            ag = by_name[lower]
            slug = ag.slug
            name = ag.name
            short_name = ag.short_name
        else:
            matches = [
                ag
                for ag in directory
                if lower in ag.name.lower() or lower in ag.slug.lower()
            ]
            if matches:
                matches.sort(key=lambda a: (len(a.name), a.slug))
                ag = matches[0]
                slug = ag.slug
                name = ag.name
                short_name = ag.short_name
            elif "-" in lower and " " not in lower:
                slug = lower
                name = lower.replace("-", " ").title()
                short_name = SLUG_TO_SHORT_NAME.get(slug, "")
            else:
                warnings.append(
                    f"Agency '{token}' could not be matched to an official Federal Register agency slug."
                )
                continue

        if slug and slug not in seen_slugs:
            seen_slugs.add(slug)
            resolved.append(
                {
                    "input": token,
                    "slug": slug,
                    "short_name": short_name,
                    "name": name,
                }
            )

    return resolved, warnings


def _normalize_str_list(raw: Any, max_len: int = 120) -> List[str]:
    if not isinstance(raw, list):
        return []
    out: List[str] = []
    seen = set()
    for val in raw:
        cleaned = scrub_pii_text(val, max_len=max_len)
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)
    return out


def _normalize_doc_agencies(raw_agencies: Any) -> Tuple[List[Dict[str, str]], List[str], str]:
    if not isinstance(raw_agencies, list):
        return [], [], ""
    normalized: List[Dict[str, str]] = []
    slugs: List[str] = []
    names: List[str] = []
    seen_slugs = set()
    for ag in raw_agencies:
        if not isinstance(ag, Mapping):
            continue
        slug = str(ag.get("slug") or "").strip().lower()
        name = scrub_pii_text(ag.get("name") or ag.get("raw_name"), max_len=180)
        if not name and not slug:
            continue
        short_name = SLUG_TO_SHORT_NAME.get(slug, "")
        key = slug or name.lower()
        if key in seen_slugs:
            continue
        seen_slugs.add(key)
        normalized.append(
            {
                "slug": slug,
                "name": name,
                "short_name": short_name,
            }
        )
        if slug:
            slugs.append(slug)
        if name:
            names.append(f"{short_name} ({name})" if short_name else name)
    return normalized, slugs, "; ".join(names)


def parse_document_record(
    raw: Mapping[str, Any], detail_enriched: bool = False
) -> Optional[Dict[str, Any]]:
    """Normalize a raw Federal Register document object into a Zero-PII record dict."""
    if not isinstance(raw, Mapping):
        return None
    doc_num = normalize_document_number(raw.get("document_number"))
    if not doc_num:
        return None

    title = scrub_pii_text(raw.get("title"), max_len=400)
    if not title:
        return None

    raw_type = str(raw.get("type") or "").strip()
    type_code = normalize_document_type(raw_type) or "NOTICE"
    doc_type_label = DOCUMENT_TYPE_LABELS.get(type_code, raw_type or "Notice")

    cfr_refs, cfr_summary = format_cfr_citations(raw.get("cfr_references"))

    docket_ids = _normalize_str_list(raw.get("docket_ids"), max_len=120)
    if not docket_ids and isinstance(raw.get("dockets"), list):
        for docket in raw.get("dockets") or []:
            if isinstance(docket, Mapping):
                did = scrub_pii_text(
                    docket.get("id") or docket.get("name"), max_len=120
                )
                if did and did not in docket_ids:
                    docket_ids.append(did)

    rins = _normalize_str_list(raw.get("regulation_id_numbers"), max_len=60)
    topics = _normalize_str_list(raw.get("topics"), max_len=120)
    agencies, agency_slugs, agency_names_summary = _normalize_doc_agencies(
        raw.get("agencies")
    )

    eo_num = str(raw.get("executive_order_number") or "").strip()
    pres_num = str(raw.get("presidential_document_number") or "").strip()
    if not eo_num and pres_num and str(raw.get("subtype") or "").lower() == "executive order":
        eo_num = pres_num

    html_url = str(raw.get("html_url") or "").strip()
    if not html_url:
        html_url = f"https://www.federalregister.gov/d/{doc_num}"
    json_url = str(raw.get("json_url") or "").strip()
    if not json_url:
        json_url = build_document_detail_url(doc_num)

    return {
        "document_number": doc_num,
        "document_type": doc_type_label,
        "document_type_code": type_code,
        "subtype": scrub_pii_text(raw.get("subtype"), max_len=120),
        "executive_order_number": eo_num,
        "presidential_document_number": pres_num,
        "title": title,
        "abstract": scrub_pii_text(raw.get("abstract"), max_len=1200),
        "action": scrub_pii_text(raw.get("action"), max_len=300),
        "dates_text": scrub_pii_text(raw.get("dates"), max_len=500),
        "publication_date": str(raw.get("publication_date") or "")[:10],
        "signing_date": str(raw.get("signing_date") or "")[:10],
        "effective_on": str(raw.get("effective_on") or "")[:10],
        "comments_close_on": str(raw.get("comments_close_on") or "")[:10],
        "citation": scrub_pii_text(raw.get("citation"), max_len=80),
        "cfr_references": cfr_refs,
        "cfr_citations_summary": cfr_summary,
        "docket_ids": docket_ids,
        "docket_ids_summary": ", ".join(docket_ids),
        "regulation_id_numbers": rins,
        "agencies": agencies,
        "agency_slugs": agency_slugs,
        "agency_names_summary": agency_names_summary,
        "topics": topics,
        "significant": bool(raw.get("significant")),
        "detail_enriched": detail_enriched,
        "html_url": html_url,
        "pdf_url": str(raw.get("pdf_url") or "").strip(),
        "comment_url": str(raw.get("comment_url") or "").strip(),
        "regulations_dot_gov_url": str(raw.get("regulations_dot_gov_url") or "").strip(),
        "body_html_url": str(raw.get("body_html_url") or "").strip(),
        "json_url": json_url,
    }


def parse_documents_search_payload(payload: Any) -> Tuple[List[Dict[str, Any]], int, int]:
    """Parse /api/v1/documents.json payload into (records, total_count, total_pages)."""
    if not isinstance(payload, Mapping):
        return [], 0, 0
    results = payload.get("results")
    records: List[Dict[str, Any]] = []
    if isinstance(results, list):
        for item in results:
            parsed = parse_document_record(item, detail_enriched=False)
            if parsed is not None:
                records.append(parsed)
    total_count = int(payload.get("count") or len(records))
    total_pages = int(payload.get("total_pages") or 1)
    return records, total_count, total_pages


def get_supported_sources_catalog() -> Dict[str, Any]:
    """Return official Federal Register API endpoints, agencies, compliance controls, and links."""
    return {
        "actor": "federal-register-rulemaking-radar-mcp",
        "publisher": "DevPulse Labs",
        "official_sources": [
            {
                "id": key,
                "label": label,
                "url": {
                    "documents": DOCUMENTS_API_URL,
                    "document_detail": DOCUMENT_DETAIL_URL_TEMPLATE,
                    "agencies": AGENCIES_API_URL,
                }[key],
                "auth_required": False,
            }
            for key, label in SOURCE_LABELS.items()
        ],
        "supported_document_types": [
            {"code": code, "label": DOCUMENT_TYPE_LABELS[code]}
            for code in SUPPORTED_DOCUMENT_TYPES
        ],
        "flagship_agencies": [
            {
                "acronym": acronym,
                "slug": slug,
                "name": name,
            }
            for acronym, (slug, name) in FLAGSHIP_AGENCIES.items()
            if acronym != "TREASURY"
        ],
        "compliance": {
            "ssrf_allowlist": ["www.federalregister.gov", "federalregister.gov"],
            "dns_pinned_https": True,
            "max_response_bytes": 32 * 1024 * 1024,
            "rate_limit_rps": 8.0,
            "zero_pii_scrubbing": True,
            "anti_bot_or_private_data": False,
        },
        "ecosystem_links": {
            "github": "https://github.com/allengoldon/federal-register-rulemaking-radar-mcp",
            "apify_catalog": "https://apify.com/devpulse_labs",
        },
    }
