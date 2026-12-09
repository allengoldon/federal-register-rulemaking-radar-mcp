"""Core execution engine for Federal Register Rulemaking, EO & Deadline Radar."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from src.billing import (
    BillingLedger,
    EVENT_ACTOR_START,
    EVENT_DOCUMENT_DETAIL_LOOKUP,
    EVENT_FEDERAL_REGISTER_QUERY,
    EVENT_RULEMAKING_SIGNAL_EMITTED,
)
from src.fetcher import FetchError, HttpNotFoundError, SafeHttpFetcher
from src.models import (
    AgencyInfo,
    FLAGSHIP_AGENCIES,
    RadarConfig,
    RadarRunResult,
    RulemakingSignal,
    normalize_document_number,
)
from src.sources import (
    AGENCIES_API_URL,
    build_document_detail_url,
    build_documents_search_url,
    parse_agencies_payload,
    parse_document_record,
    parse_documents_search_payload,
    resolve_agency_tokens,
)

DOC_TYPE_URGENCY_BASE: Dict[str, float] = {
    "RULE": 68.0,
    "PRORULE": 64.0,
    "PRESDOCU": 66.0,
    "NOTICE": 46.0,
}


def _parse_iso_date(date_str: str) -> Optional[datetime]:
    cleaned = (date_str or "").strip()[:10]
    if not cleaned:
        return None
    try:
        return datetime.strptime(cleaned, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def compute_urgency_and_deadline_score(
    record: Mapping[str, Any], reference_dt: datetime
) -> Tuple[float, str, Optional[int], Optional[int], str]:
    """Compute 0-100 Regulatory Urgency & Comment Deadline score and deadline metrics."""
    ref_day = reference_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    type_code = str(record.get("document_type_code") or "NOTICE").upper()
    subtype = str(record.get("subtype") or "").strip().lower()

    score = DOC_TYPE_URGENCY_BASE.get(type_code, 46.0)
    if type_code == "PRESDOCU" and subtype == "executive order":
        score = 74.0

    comments_dt = _parse_iso_date(str(record.get("comments_close_on") or ""))
    days_until_comments: Optional[int] = None
    if comments_dt is not None:
        days_until_comments = (comments_dt - ref_day).days
        if 0 <= days_until_comments <= 7:
            score += 22.0
        elif 8 <= days_until_comments <= 14:
            score += 17.0
        elif 15 <= days_until_comments <= 30:
            score += 12.0
        elif 31 <= days_until_comments <= 60:
            score += 7.0
        elif days_until_comments > 60:
            score += 3.0

    effective_dt = _parse_iso_date(str(record.get("effective_on") or ""))
    days_until_effective: Optional[int] = None
    if effective_dt is not None:
        days_until_effective = (effective_dt - ref_day).days
        if 0 <= days_until_effective <= 14:
            score += 14.0
        elif 15 <= days_until_effective <= 30:
            score += 10.0
        elif 31 <= days_until_effective <= 90:
            score += 5.0
        elif -7 <= days_until_effective < 0:
            score += 4.0

    if record.get("significant"):
        score += 10.0
    if record.get("cfr_references"):
        score += 5.0
    if record.get("docket_ids") or record.get("regulation_id_numbers"):
        score += 3.0

    pub_dt = _parse_iso_date(str(record.get("publication_date") or ""))
    if pub_dt is not None:
        age_days = max(0, (ref_day - pub_dt).days)
        if age_days <= 3:
            score += 6.0
        elif age_days <= 14:
            score += 4.0
        elif age_days <= 30:
            score += 2.0

    bounded = round(max(0.0, min(100.0, score)), 1)
    if bounded >= 85.0:
        tier = "critical"
    elif bounded >= 70.0:
        tier = "high"
    elif bounded >= 50.0:
        tier = "medium"
    else:
        tier = "low"

    if days_until_comments is not None and 0 <= days_until_comments <= 14:
        deadline_status = "comment_closing_soon"
    elif days_until_comments is not None and days_until_comments > 14:
        deadline_status = "comment_open"
    elif days_until_effective is not None and 0 <= days_until_effective <= 30:
        deadline_status = "effective_imminent"
    elif days_until_comments is not None and days_until_comments < 0:
        deadline_status = "comment_closed"
    else:
        deadline_status = "published"

    return bounded, tier, days_until_comments, days_until_effective, deadline_status


def compute_relevance_score(
    record: Mapping[str, Any], search_terms: Sequence[str]
) -> Tuple[float, List[str]]:
    """Compute 0-100 keyword relevance score across Federal Register document fields."""
    if not search_terms:
        return 75.0, []

    haystack = " ".join(
        [
            str(record.get("document_number") or ""),
            str(record.get("title") or ""),
            str(record.get("abstract") or ""),
            str(record.get("action") or ""),
            str(record.get("dates_text") or ""),
            str(record.get("cfr_citations_summary") or ""),
            str(record.get("docket_ids_summary") or ""),
            str(record.get("agency_names_summary") or ""),
            " ".join(record.get("topics") or []),
            str(record.get("subtype") or ""),
        ]
    ).lower()

    matched: List[str] = []
    for term in search_terms:
        lowered = term.lower()
        if lowered in haystack:
            matched.append(term)
            continue
        tokens = [tok for tok in lowered.split() if len(tok) >= 3]
        if tokens and all(tok in haystack for tok in tokens):
            matched.append(term)

    if not matched:
        return 30.0, []

    ratio = len(matched) / max(1, len(search_terms))
    score = 55.0 + 45.0 * ratio
    return round(min(100.0, score), 1), matched


def _format_days_badge(days: Optional[int], date_str: str) -> str:
    if not date_str:
        return "—"
    if days is None:
        return date_str
    if days < 0:
        return f"{date_str} ({abs(days)}d ago)"
    if days == 0:
        return f"{date_str} (TODAY)"
    return f"{date_str} ({days}d)"


def render_federal_register_brief(
    run_timestamp: str,
    config: RadarConfig,
    resolved_agencies: Sequence[Mapping[str, Any]],
    signals: Sequence[RulemakingSignal],
    billing: Mapping[str, Any],
    warnings: Sequence[str],
) -> str:
    """Render executive FEDERAL_REGISTER_BRIEF.md Markdown report."""
    agencies_label = (
        ", ".join(
            f"{ag.get('short_name') or ag.get('slug')}" for ag in resolved_agencies
        )
        if resolved_agencies
        else "_(All Federal Agencies)_"
    )
    lines: List[str] = [
        "# US Federal Register Rulemaking, EO & Deadline Intelligence Brief",
        "",
        f"- **Generated (UTC):** `{run_timestamp}`",
        f"- **Agencies:** {agencies_label}",
        f"- **Document Types:** {', '.join(config.document_types)}",
        (
            f"- **Lookback Window:** `{config.lookback_days} days`"
            if config.lookback_days > 0
            else "- **Lookback Window:** `All matching dates`"
        ),
        (
            f"- **Returned Signals:** `{len(signals)}` | "
            f"**PPE Charge:** `${billing.get('total_usd', 0.0):.4f}`"
        ),
        "",
    ]

    if config.query:
        lines.insert(4, f"- **Search Query:** `{config.query}`")

    if warnings:
        lines.append("## Run Warnings")
        lines.append("")
        for warn in warnings:
            lines.append(f"- {warn}")
        lines.append("")

    deadline_signals = [
        s
        for s in signals
        if (s.days_until_comments_close is not None and s.days_until_comments_close >= 0)
        or (s.days_until_effective is not None and 0 <= s.days_until_effective <= 60)
    ]
    if deadline_signals:
        deadline_signals.sort(
            key=lambda s: (
                s.days_until_comments_close
                if s.days_until_comments_close is not None and s.days_until_comments_close >= 0
                else 9999,
                s.days_until_effective
                if s.days_until_effective is not None and s.days_until_effective >= 0
                else 9999,
                -s.urgency_score,
            )
        )
        lines.extend(
            [
                "## Active Comment Deadlines & Imminent Effective Dates",
                "",
                "| Doc # | Type | Agency | Comments Close | Effective On | CFR | Docket IDs | Urgency |",
                "| --- | --- | --- | --- | --- | --- | --- | ---: |",
            ]
        )
        for sig in deadline_signals[:15]:
            c_badge = _format_days_badge(
                sig.days_until_comments_close, sig.comments_close_on
            )
            e_badge = _format_days_badge(sig.days_until_effective, sig.effective_on)
            ag_short = ", ".join(
                (a.get("short_name") or a.get("slug") or "") for a in sig.agencies
            ) or "Federal"
            lines.append(
                f"| `{sig.document_number}` | {sig.subtype or sig.document_type} | "
                f"{ag_short} | {c_badge} | {e_badge} | "
                f"{sig.cfr_citations_summary or '—'} | {sig.docket_ids_summary or '—'} | "
                f"`{sig.urgency_score}` ({sig.urgency_tier}) |"
            )
        lines.append("")

    lines.extend(
        [
            "## Prioritized Rulemaking & Executive Order Signals",
            "",
        ]
    )
    if not signals:
        lines.append("_No Federal Register documents matched the configured filters._")
        lines.append("")
    else:
        lines.extend(
            [
                "| Urgency | Doc # | Type | Published | Agencies | Title | CFR / Dockets | Link |",
                "| --- | --- | --- | --- | --- | --- | --- | --- |",
            ]
        )
        for sig in signals:
            type_disp = sig.subtype or sig.document_type
            if sig.executive_order_number:
                type_disp = f"EO {sig.executive_order_number}"
            ag_short = ", ".join(
                (a.get("short_name") or a.get("name") or "") for a in sig.agencies[:2]
            ) or "Federal"
            cfr_docket = " / ".join(
                part
                for part in (sig.cfr_citations_summary, sig.docket_ids_summary)
                if part
            ) or "—"
            safe_title = sig.title.replace("|", "\\|")
            lines.append(
                f"| `{sig.urgency_score}` ({sig.urgency_tier}) | `{sig.document_number}` | "
                f"{type_disp} | {sig.publication_date} | {ag_short} | "
                f"{safe_title[:110]} | {cfr_docket[:60]} | [FR Doc]({sig.html_url}) |"
            )
        lines.append("")

        lines.extend(["## Top Signal Abstracts & Action Dates", ""])
        for sig in signals[:8]:
            type_disp = (
                f"Executive Order {sig.executive_order_number}"
                if sig.executive_order_number
                else (sig.subtype or sig.document_type)
            )
            lines.append(f"### `{sig.document_number}` — {sig.title}")
            lines.append(
                f"- **Type:** {type_disp} | **Urgency:** `{sig.urgency_score}/100` (`{sig.urgency_tier}`) | "
                f"**Citation:** `{sig.citation or 'N/A'}` | **Significant (EO 12866):** `{sig.significant}`"
            )
            lines.append(
                f"- **Agencies:** {sig.agency_names_summary or 'N/A'} | "
                f"**CFR:** {sig.cfr_citations_summary or 'N/A'} | "
                f"**Dockets:** {sig.docket_ids_summary or 'N/A'}"
            )
            lines.append(
                f"- **Dates:** Published `{sig.publication_date}` | "
                f"Comments Close `{_format_days_badge(sig.days_until_comments_close, sig.comments_close_on)}` | "
                f"Effective `{_format_days_badge(sig.days_until_effective, sig.effective_on)}`"
            )
            if sig.action:
                lines.append(f"- **Action:** {sig.action}")
            if sig.abstract:
                lines.append(f"- **Abstract:** {sig.abstract}")
            if sig.comment_url or sig.regulations_dot_gov_url:
                lines.append(
                    f"- **Public Comment Link:** {sig.comment_url or sig.regulations_dot_gov_url}"
                )
            lines.append("")

    lines.extend(
        [
            "## Compliance & PPE Billing Summary",
            "",
            "- **Official Endpoints:** `www.federalregister.gov/api/v1/documents.json`, `/documents/{document_number}.json`, `/agencies.json` (unauthenticated official US Government JSON APIs).",
            "- **SSRF & Zero-PII Guarantees:** DNS-pinned HTTPS port `443` allowlist (`www.federalregister.gov` / `federalregister.gov` only), 32 MiB bounded response decompression, Zero-PII text scrubbing.",
            f"- **PPE Events Charged:** `{billing.get('events', {})}` (Total: `${billing.get('total_usd', 0.0):.4f}`)",
            "",
        ]
    )
    return "\n".join(lines)


class RadarEngine:
    """Orchestrates Federal Register queries, urgency/deadline scoring, detail lookup, and PPE billing."""

    def __init__(
        self,
        fetcher: Optional[SafeHttpFetcher] = None,
        now_fn: Optional[Callable[[], datetime]] = None,
    ) -> None:
        self._fetcher = fetcher
        self._now_fn = now_fn or (lambda: datetime.now(timezone.utc))
        self._cached_agencies: Optional[List[AgencyInfo]] = None

    def _get_fetcher(self, user_agent: str) -> SafeHttpFetcher:
        if self._fetcher is not None:
            return self._fetcher
        return SafeHttpFetcher(user_agent=user_agent)

    def _load_agencies_directory(
        self,
        fetcher: SafeHttpFetcher,
        ledger: Optional[BillingLedger],
        warnings: List[str],
    ) -> List[AgencyInfo]:
        if self._cached_agencies is not None:
            return self._cached_agencies
        if ledger is not None and not ledger.charge(EVENT_FEDERAL_REGISTER_QUERY, 1):
            warnings.append("Stopped before agencies.json query: PPE budget cap reached.")
            return []
        try:
            payload = fetcher.get_json(AGENCIES_API_URL)
        except FetchError as exc:
            warnings.append(f"Failed fetching agencies.json: {exc}")
            return []
        parsed = parse_agencies_payload(payload)
        self._cached_agencies = parsed
        return parsed

    def list_agencies(
        self,
        search: str = "",
        max_results: int = 50,
        max_budget_usd: Optional[float] = None,
        user_agent: str = "",
    ) -> Dict[str, Any]:
        """Fetch official /api/v1/agencies.json directory and filter by keyword/acronym."""
        ledger = BillingLedger(max_budget_usd=max_budget_usd)
        ledger.charge(EVENT_ACTOR_START, 1)
        fetcher = self._get_fetcher(user_agent)
        warnings: List[str] = []
        agencies = self._load_agencies_directory(fetcher, ledger, warnings)
        term = search.strip().lower()
        filtered = [
            ag
            for ag in agencies
            if not term
            or term in ag.slug.lower()
            or term in ag.short_name.lower()
            or term in ag.name.lower()
        ]
        limited = filtered[: max(1, min(500, int(max_results)))]
        return {
            "total_agencies": len(agencies),
            "matched_count": len(filtered),
            "agencies": [ag.to_dict() for ag in limited],
            "billing": ledger.to_dict(),
            "warnings": warnings,
        }

    def lookup_document(
        self,
        document_number: str,
        max_budget_usd: Optional[float] = None,
        user_agent: str = "",
    ) -> Dict[str, Any]:
        """Fetch and score a single official /api/v1/documents/{document_number}.json record."""
        normalized = normalize_document_number(document_number)
        if not normalized:
            raise ValueError(f"Invalid Federal Register document number: {document_number!r}")

        ref_dt = self._now_fn()
        ledger = BillingLedger(max_budget_usd=max_budget_usd)
        ledger.charge(EVENT_ACTOR_START, 1)
        if not ledger.charge(EVENT_DOCUMENT_DETAIL_LOOKUP, 1):
            raise RuntimeError("PPE budget cap reached before document detail lookup.")

        fetcher = self._get_fetcher(user_agent)
        url = build_document_detail_url(normalized)
        payload = fetcher.get_json(url)
        record = parse_document_record(payload, detail_enriched=True)
        if record is None:
            raise FetchError(f"Empty or invalid document detail payload for {normalized}.")

        signal = self._build_signal(record, ref_dt=ref_dt, search_terms=())
        ledger.charge(EVENT_RULEMAKING_SIGNAL_EMITTED, 1)
        return {
            "run_timestamp": ref_dt.isoformat(),
            "document_number": signal.document_number,
            "signal": signal.to_dict(),
            "billing": ledger.to_dict(),
        }

    def _build_signal(
        self,
        record: Mapping[str, Any],
        ref_dt: datetime,
        search_terms: Sequence[str],
    ) -> RulemakingSignal:
        (
            urgency_score,
            urgency_tier,
            days_comments,
            days_effective,
            deadline_status,
        ) = compute_urgency_and_deadline_score(record, ref_dt)
        relevance_score, matched_kw = compute_relevance_score(record, search_terms)
        if search_terms:
            priority_score = round(0.70 * urgency_score + 0.30 * relevance_score, 1)
        else:
            priority_score = urgency_score

        doc_num = str(record["document_number"])
        return RulemakingSignal(
            signal_id=f"fr:{doc_num}",
            document_number=doc_num,
            document_type=str(record.get("document_type") or "Notice"),
            document_type_code=str(record.get("document_type_code") or "NOTICE"),
            subtype=str(record.get("subtype") or ""),
            executive_order_number=str(record.get("executive_order_number") or ""),
            presidential_document_number=str(
                record.get("presidential_document_number") or ""
            ),
            title=str(record.get("title") or ""),
            abstract=str(record.get("abstract") or ""),
            action=str(record.get("action") or ""),
            dates_text=str(record.get("dates_text") or ""),
            publication_date=str(record.get("publication_date") or ""),
            signing_date=str(record.get("signing_date") or ""),
            effective_on=str(record.get("effective_on") or ""),
            comments_close_on=str(record.get("comments_close_on") or ""),
            days_until_comments_close=days_comments,
            days_until_effective=days_effective,
            deadline_status=deadline_status,
            citation=str(record.get("citation") or ""),
            cfr_references=list(record.get("cfr_references") or []),
            cfr_citations_summary=str(record.get("cfr_citations_summary") or ""),
            docket_ids=list(record.get("docket_ids") or []),
            docket_ids_summary=str(record.get("docket_ids_summary") or ""),
            regulation_id_numbers=list(record.get("regulation_id_numbers") or []),
            agencies=list(record.get("agencies") or []),
            agency_slugs=list(record.get("agency_slugs") or []),
            agency_names_summary=str(record.get("agency_names_summary") or ""),
            topics=list(record.get("topics") or []),
            significant=bool(record.get("significant")),
            urgency_score=urgency_score,
            relevance_match_score=relevance_score,
            priority_score=priority_score,
            urgency_tier=urgency_tier,
            matched_keywords=matched_kw,
            detail_enriched=bool(record.get("detail_enriched")),
            html_url=str(record.get("html_url") or ""),
            pdf_url=str(record.get("pdf_url") or ""),
            comment_url=str(record.get("comment_url") or ""),
            regulations_dot_gov_url=str(record.get("regulations_dot_gov_url") or ""),
            body_html_url=str(record.get("body_html_url") or ""),
            json_url=str(record.get("json_url") or ""),
            zero_pii_verified=True,
        )

    def run(self, config: RadarConfig) -> RadarRunResult:
        ref_dt = self._now_fn()
        run_timestamp = ref_dt.isoformat()
        ledger = BillingLedger(max_budget_usd=config.max_budget_usd)
        warnings: List[str] = []

        ledger.charge(EVENT_ACTOR_START, 1)
        fetcher = self._get_fetcher(config.user_agent)

        resolved_agencies: List[Dict[str, str]] = []
        if config.agencies:
            needs_directory = any(
                ag.upper() not in FLAGSHIP_AGENCIES for ag in config.agencies
            )
            directory: List[AgencyInfo] = []
            if needs_directory:
                directory = self._load_agencies_directory(fetcher, ledger, warnings)
            resolved_agencies, ag_warnings = resolve_agency_tokens(
                config.agencies, directory=directory
            )
            warnings.extend(ag_warnings)

        agency_slugs = [ag["slug"] for ag in resolved_agencies]
        records_by_doc_num: Dict[str, Dict[str, Any]] = {}
        total_scanned = 0

        for doc_num in config.document_numbers:
            if not ledger.charge(EVENT_DOCUMENT_DETAIL_LOOKUP, 1):
                warnings.append(
                    "Stopped direct document detail lookups: PPE budget cap reached."
                )
                break
            try:
                detail_payload = fetcher.get_json(build_document_detail_url(doc_num))
                parsed = parse_document_record(detail_payload, detail_enriched=True)
                if parsed is not None:
                    records_by_doc_num[parsed["document_number"]] = parsed
                    total_scanned += 1
            except HttpNotFoundError:
                warnings.append(f"Federal Register document '{doc_num}' not found (404).")
            except FetchError as exc:
                warnings.append(f"Failed detail lookup for '{doc_num}': {exc}")

        should_search = not config.document_numbers or bool(
            config.query
            or agency_slugs
            or config.cfr_title
            or config.significant_only
            or config.open_comments_only
        )
        if should_search and not (config.agencies and not agency_slugs and not config.document_numbers):
            pub_gte: Optional[str] = None
            pub_lte: Optional[str] = None
            if config.lookback_days > 0:
                pub_lte = ref_dt.strftime("%Y-%m-%d")
                pub_gte = (ref_dt - timedelta(days=config.lookback_days)).strftime(
                    "%Y-%m-%d"
                )
            comment_gte = (
                ref_dt.strftime("%Y-%m-%d") if config.open_comments_only else None
            )

            per_page = min(50, max(20, config.max_output_items))
            for page in range(1, config.max_pages + 1):
                if not ledger.charge(EVENT_FEDERAL_REGISTER_QUERY, 1):
                    warnings.append(
                        "Stopped Federal Register search pagination: PPE budget cap reached."
                    )
                    break
                search_url = build_documents_search_url(
                    document_types=config.document_types,
                    agency_slugs=agency_slugs,
                    query=config.query,
                    publication_date_gte=pub_gte,
                    publication_date_lte=pub_lte,
                    comment_date_gte=comment_gte,
                    cfr_title=config.cfr_title,
                    significant_only=config.significant_only,
                    order=config.order,
                    per_page=per_page,
                    page=page,
                )
                try:
                    payload = fetcher.get_json(search_url)
                except FetchError as exc:
                    warnings.append(
                        f"Federal Register documents.json page {page} failed: {exc}"
                    )
                    break
                page_records, _, total_pages = parse_documents_search_payload(payload)
                total_scanned += len(page_records)
                for rec in page_records:
                    dn = rec["document_number"]
                    if dn not in records_by_doc_num:
                        records_by_doc_num[dn] = rec
                if not page_records or page >= total_pages:
                    break

        search_terms = config.search_terms
        preliminary_signals = [
            self._build_signal(rec, ref_dt=ref_dt, search_terms=search_terms)
            for rec in records_by_doc_num.values()
        ]
        preliminary_signals.sort(
            key=lambda s: (
                s.priority_score,
                s.urgency_score,
                s.publication_date,
                s.document_number,
            ),
            reverse=True,
        )

        if config.enrich_details and config.max_detail_lookups > 0 and not ledger.budget_stopped:
            enriched_count = 0
            for sig in preliminary_signals:
                if enriched_count >= config.max_detail_lookups:
                    break
                if sig.detail_enriched:
                    continue
                if not ledger.charge(EVENT_DOCUMENT_DETAIL_LOOKUP, 1):
                    warnings.append(
                        "Stopped optional detail enrichment: PPE budget cap reached."
                    )
                    break
                try:
                    detail_payload = fetcher.get_json(
                        build_document_detail_url(sig.document_number)
                    )
                    parsed = parse_document_record(detail_payload, detail_enriched=True)
                    if parsed is not None:
                        records_by_doc_num[sig.document_number] = parsed
                    enriched_count += 1
                except HttpNotFoundError:
                    enriched_count += 1
                except FetchError as exc:
                    warnings.append(
                        f"Detail enrichment skipped for {sig.document_number}: {exc}"
                    )
                    break

        final_candidates = [
            self._build_signal(rec, ref_dt=ref_dt, search_terms=search_terms)
            for rec in records_by_doc_num.values()
        ]
        final_candidates.sort(
            key=lambda s: (s.priority_score, s.urgency_score, s.publication_date, s.document_number),
            reverse=True,
        )

        emitted: List[RulemakingSignal] = []
        for sig in final_candidates[: config.max_output_items]:
            if not ledger.charge(EVENT_RULEMAKING_SIGNAL_EMITTED, 1):
                warnings.append(
                    "Stopped emitting rulemaking signals: PPE budget cap reached."
                )
                break
            emitted.append(sig)

        billing_dict = ledger.to_dict()
        markdown_brief = render_federal_register_brief(
            run_timestamp=run_timestamp,
            config=config,
            resolved_agencies=resolved_agencies,
            signals=emitted,
            billing=billing_dict,
            warnings=warnings,
        )

        query_summary = {
            "agencies_requested": list(config.agencies),
            "agency_slugs": agency_slugs,
            "document_types": list(config.document_types),
            "query": config.query,
            "keywords": list(config.keywords),
            "document_numbers": list(config.document_numbers),
            "cfr_title": config.cfr_title,
            "significant_only": config.significant_only,
            "open_comments_only": config.open_comments_only,
            "lookback_days": config.lookback_days,
            "enrich_details": config.enrich_details,
            "max_detail_lookups": config.max_detail_lookups,
            "max_pages": config.max_pages,
            "max_output_items": config.max_output_items,
        }

        return RadarRunResult(
            run_timestamp=run_timestamp,
            query_summary=query_summary,
            total_scanned=total_scanned,
            total_returned=len(emitted),
            resolved_agencies=resolved_agencies,
            signals=emitted,
            billing=billing_dict,
            markdown_brief=markdown_brief,
            warnings=warnings,
        )
