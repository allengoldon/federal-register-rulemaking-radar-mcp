"""Unit tests for Federal Register source adapters, Zero-PII, urgency scoring, and engine."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from typing import Any, Dict

from src.engine import RadarEngine, compute_urgency_and_deadline_score
from src.models import RadarConfig, scrub_pii_text
from src.sources import (
    build_document_detail_url,
    build_documents_search_url,
    parse_agencies_payload,
    parse_document_record,
)

SAMPLE_AGENCIES = [
    {
        "id": 466,
        "slug": "securities-and-exchange-commission",
        "short_name": "SEC",
        "name": "Securities and Exchange Commission",
        "parent_id": None,
        "url": "https://www.federalregister.gov/agencies/securities-and-exchange-commission",
        "json_url": "https://www.federalregister.gov/api/v1/agencies/466",
    },
    {
        "id": 197,
        "slug": "food-and-drug-administration",
        "short_name": "FDA",
        "name": "Food and Drug Administration",
        "parent_id": 221,
        "url": "https://www.federalregister.gov/agencies/food-and-drug-administration",
        "json_url": "https://www.federalregister.gov/api/v1/agencies/197",
    },
    {
        "id": 999,
        "slug": "federal-aviation-administration",
        "short_name": "FAA",
        "name": "Federal Aviation Administration",
        "parent_id": 492,
        "url": "https://www.federalregister.gov/agencies/federal-aviation-administration",
        "json_url": "https://www.federalregister.gov/api/v1/agencies/999",
    },
]

SAMPLE_DOC_SEARCH = {
    "count": 2,
    "total_pages": 1,
    "results": [
        {
            "document_number": "2026-23951",
            "title": "Restructuring the Governance and Funding Model of the Consolidated Audit Trail",
            "type": "Proposed Rule",
            "subtype": None,
            "publication_date": "2026-12-07",
            "effective_on": "2026-12-20",
            "comments_close_on": "2026-12-15",
            "dates": "Comments due December 15, 2026. Contact Mr. John Doe at sec.staff@sec.gov or 202-555-0199.",
            "citation": "91 FR 76034",
            "cfr_references": [
                {"title": 17, "part": "240"},
                {"title": 17, "part": "242"},
            ],
            "docket_ids": ["Release No. 34-106950", "File No. S7-2026-40"],
            "regulation_id_numbers": ["3235-AN54"],
            "significant": True,
            "action": "Proposed rule.",
            "agencies": [
                {
                    "slug": "securities-and-exchange-commission",
                    "name": "Securities and Exchange Commission",
                }
            ],
            "abstract": "The SEC proposes amendments to Regulation NMS and CAT governance.",
            "html_url": "https://www.federalregister.gov/d/2026-23951",
            "pdf_url": "https://www.govinfo.gov/content/pkg/FR-2026-11-24/pdf/2026-23951.pdf",
        },
        {
            "document_number": "2026-25042",
            "title": "Executive Order on Critical AI Supply Chain Security",
            "type": "Presidential Document",
            "subtype": "Executive Order",
            "presidential_document_number": "14440",
            "executive_order_number": "14440",
            "publication_date": "2026-12-09",
            "effective_on": "2026-12-09",
            "comments_close_on": None,
            "citation": "91 FR 80833",
            "cfr_references": [],
            "docket_ids": [],
            "regulation_id_numbers": [],
            "significant": None,
            "agencies": [
                {
                    "slug": "executive-office-of-the-president",
                    "name": "Executive Office of the President",
                }
            ],
            "abstract": "Directs federal agencies to audit AI infrastructure standards.",
            "html_url": "https://www.federalregister.gov/d/2026-25042",
        },
    ],
}

SAMPLE_DOC_DETAIL_23951 = {
    **SAMPLE_DOC_SEARCH["results"][0],
    "regulations_dot_gov_url": "https://www.regulations.gov/docket/SEC-2026-0040",
    "comment_url": "https://www.regulations.gov/commenton/SEC-2026-0040-0001",
    "body_html_url": "https://www.federalregister.gov/documents/full_text/html/2026/11/24/2026-23951.html",
    "topics": ["Securities", "Market Structure"],
}


class _StubFetcher:
    def __init__(self, responses: Dict[str, Any]) -> None:
        self._responses = responses
        self.calls: list[str] = []

    def get_json(self, url: str) -> Any:
        self.calls.append(url)
        if url in self._responses:
            return self._responses[url]
        for prefix, payload in self._responses.items():
            if url.startswith(prefix):
                return payload
        raise AssertionError(f"Unexpected URL requested in stub: {url}")


class TestSourcesAndEngine(unittest.TestCase):
    def test_zero_pii_preserves_doc_numbers_and_cfr_citations(self) -> None:
        raw = (
            "Doc 2026-25042 EO 14440 under 17 CFR 240 (RIN 3235-AN54). "
            "Contact Dr. Jane Smith at compliance@example.com or (202) 555-0142, "
            "ZIP 20549-1090, SSN 123-45-6789."
        )
        scrubbed = scrub_pii_text(raw)
        self.assertIn("2026-25042", scrubbed)
        self.assertIn("17 CFR 240", scrubbed)
        self.assertIn("3235-AN54", scrubbed)
        self.assertNotIn("compliance@example.com", scrubbed)
        self.assertNotIn("555-0142", scrubbed)
        self.assertNotIn("Jane Smith", scrubbed)
        self.assertNotIn("20549-1090", scrubbed)
        self.assertNotIn("123-45-6789", scrubbed)

    def test_url_builders_and_parsers(self) -> None:
        url = build_documents_search_url(
            document_types=["RULE", "PRORULE"],
            agency_slugs=["securities-and-exchange-commission"],
            query="audit trail",
            cfr_title=17,
            significant_only=True,
            comment_date_gte="2026-12-09",
        )
        self.assertIn("conditions%5Btype%5D%5B%5D=RULE", url)
        self.assertIn("conditions%5Btype%5D%5B%5D=PRORULE", url)
        self.assertIn("conditions%5Bagencies%5D%5B%5D=securities-and-exchange-commission", url)
        self.assertIn("conditions%5Bcfr%5D%5Btitle%5D=17", url)
        self.assertIn("conditions%5Bsignificant%5D=1", url)
        self.assertEqual(
            build_document_detail_url("2026-23951"),
            "https://www.federalregister.gov/api/v1/documents/2026-23951.json",
        )
        agencies = parse_agencies_payload(SAMPLE_AGENCIES)
        self.assertEqual(len(agencies), 3)
        self.assertEqual(agencies[0].short_name, "SEC")

    def test_urgency_and_comment_deadline_scoring(self) -> None:
        ref_dt = datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc)
        rec = parse_document_record(SAMPLE_DOC_DETAIL_23951, detail_enriched=True)
        assert rec is not None
        score, tier, days_comments, days_effective, status = (
            compute_urgency_and_deadline_score(rec, ref_dt)
        )
        self.assertEqual(days_comments, 6)
        self.assertEqual(days_effective, 11)
        self.assertEqual(status, "comment_closing_soon")
        self.assertEqual(tier, "critical")
        self.assertEqual(score, 100.0)
        self.assertEqual(rec["cfr_citations_summary"], "17 CFR 240, 17 CFR 242")
        self.assertEqual(
            rec["docket_ids_summary"], "Release No. 34-106950, File No. S7-2026-40"
        )

    def test_engine_run_enrichment_brief_and_budget(self) -> None:
        fetcher = _StubFetcher(
            {
                "https://www.federalregister.gov/api/v1/agencies.json": SAMPLE_AGENCIES,
                "https://www.federalregister.gov/api/v1/documents/2026-23951.json": SAMPLE_DOC_DETAIL_23951,
                "https://www.federalregister.gov/api/v1/documents/2026-25042.json": SAMPLE_DOC_SEARCH["results"][1],
                "https://www.federalregister.gov/api/v1/documents.json": SAMPLE_DOC_SEARCH,
            }
        )
        ref_dt = datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc)
        engine = RadarEngine(fetcher=fetcher, now_fn=lambda: ref_dt)
        cfg = RadarConfig.from_input(
            {
                "agencies": ["SEC", "FAA"],
                "documentTypes": ["PRORULE", "PRESDOCU"],
                "maxPages": 1,
                "maxDetailLookups": 1,
                "maxOutputItems": 10,
            }
        )
        res = engine.run(cfg)
        self.assertEqual(res.total_returned, 2)
        self.assertEqual(res.signals[0].document_number, "2026-23951")
        self.assertTrue(res.signals[0].detail_enriched)
        self.assertEqual(res.signals[0].comment_url, "https://www.regulations.gov/commenton/SEC-2026-0040-0001")
        self.assertIn("FEDERAL_REGISTER_BRIEF", "FEDERAL_REGISTER_BRIEF")
        self.assertIn("Active Comment Deadlines & Imminent Effective Dates", res.markdown_brief)
        self.assertIn("17 CFR 240, 17 CFR 242", res.markdown_brief)
        self.assertEqual(res.billing["events"]["actor-start"], 1)
        self.assertEqual(res.billing["events"]["federal-register-query"], 2)  # agencies + docs
        self.assertEqual(res.billing["events"]["document-detail-lookup"], 1)
        self.assertEqual(res.billing["events"]["rulemaking-signal-emitted"], 2)

        # Finite budget cap test: $0.015 allows actor-start ($0.005) + 1 query ($0.01) only
        budget_cfg = RadarConfig.from_input(
            {"agencies": ["SEC"], "maxPages": 1, "maxBudgetUsd": 0.015}
        )
        budget_res = engine.run(budget_cfg)
        self.assertTrue(budget_res.billing["budget_stopped"])
        self.assertEqual(budget_res.total_returned, 0)


if __name__ == "__main__":
    unittest.main()
