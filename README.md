# Federal Register Rulemaking, EO & Deadline Radar MCP

Monitor live US **Federal Register** Final Rules, Proposed Rules, Notices, and **Presidential Executive Orders** directly via official unauthenticated US Government JSON APIs (`www.federalregister.gov/api/v1/documents.json`, `/documents/{document_number}.json`, and `/agencies.json`) from a single Apify Actor, `uvx`-installable CLI, or Hosted/Stdio **Model Context Protocol (MCP)** server.

> **Run 24×7 Hosted or Upgrade Your Workflow:**
> - **Run Hosted on Apify Store / Cloud MCP:** [Apify Store (`devpulse_labs/federal-register-rulemaking-radar-mcp`)](https://apify.com/devpulse_labs/federal-register-rulemaking-radar-mcp) · [One-Click Hosted MCP (`mcp.apify.com`)](https://mcp.apify.com/?actors=devpulse_labs/federal-register-rulemaking-radar-mcp) · [GitHub Source](https://github.com/allengoldon/federal-register-rulemaking-radar-mcp)
> - **Need Executive White-Label SEC EDGAR, Federal Register & OFAC Compliance Briefs?** → [**US Regulatory Intelligence Pack ($49 Solo / $99 Team)**](https://havsoul.gumroad.com/l/us-regulatory-sec-federal-register-pack) · [**Live White-Label RegTech Brief Preview (`Cmd/Ctrl+P` → PDF)**](https://allengoldon.github.io/previews/us-regulatory-sec-federal-register-dossier.html)
> - **Get All 10+ Engineering, GEO, DevSecOps & MCP Kits (Save 60%+):** → [**DevPulse All-Access Bundle ($99 Solo / $149 Team)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle)
> - **Enforce Automated GitHub CI/CD PR Blocking Gates:** → [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate)

Built for regulatory compliance teams, corporate legal & government affairs groups, fintech/healthcare/energy policy analysts, and AI research agents requiring structured agency filtering (`SEC`, `FDA`, `FTC`, `EPA`, `OFAC`, `Treasury`, `FCC`, `CMS`, `EOP`), CFR title citations, docket IDs, RIN tracking, `0–100` Regulatory Urgency & Comment Deadline scoring, and Zero-PII `FEDERAL_REGISTER_BRIEF.md` executive briefs without HTML scraping or paid API keys.

---

## Key Capabilities

- **100% Official Unauthenticated US Federal Register JSON APIs:**
  - **Documents Search API:** `https://www.federalregister.gov/api/v1/documents.json` (`RULE`, `PRORULE`, `NOTICE`, `PRESDOCU`, agency slugs, CFR titles, EO 12866 significance, open comment deadlines, and full-text search).
  - **Document Detail Lookup API:** `https://www.federalregister.gov/api/v1/documents/{document_number}.json` (full dockets, RINs, Regulations.gov links, CFR references, effective dates, comment closing dates, and Presidential Executive Order numbers).
  - **Agencies Directory API:** `https://www.federalregister.gov/api/v1/agencies.json` (470+ federal agencies resolved by acronym, slug, or keyword).
- **0–100 Regulatory Urgency & Comment Deadline Scoring:** Ranks documents by document type/subtype (`Executive Order`, `Final Rule`, `Proposed Rule`, `Notice`), days remaining until `comments_close_on`, days until `effective_on`, EO 12866 `significant` flag, CFR citations, docket/RIN presence, and publication recency (`critical >= 85`, `high >= 70`, `medium >= 50`, `low < 50`).
- **Executive Markdown Brief (`FEDERAL_REGISTER_BRIEF.md`):** Highlights active comment deadlines and imminent effective dates in a deadline countdown table alongside top rulemakings, Executive Orders, CFR citations, and docket IDs.
- **Zero-PII Compliance by Design:** Official public regulatory notices only; scrubs any incidental contact emails, phone numbers, SSNs, ZIP+4 postal codes, and honorific personal names from free-text fields while preserving document numbers and CFR citations.
- **DNS-Pinned SSRF Allowlist & Bounded Reads:** Restricts HTTPS port `443` strictly to allowlisted `www.federalregister.gov` and `federalregister.gov` hosts, pins validated public IPs across TCP connect, validates redirect hops, enforces `<= 8 req/s` spacing with `Retry-After` backoff, and caps bounded gzip/deflate decompression at `32 MiB`.
- **Exact Micro-USD PPE Ledger:** Supports Apify Pay-Per-Event (PPE) billing with `math.isfinite()` protection for Unlimited budgets and graceful soft-stopping under finite caps.

---

## Quick Start (`uvx` Zero-Install MCP & CLI)

Run directly as a stdio MCP server with **`uvx`** (no manual cloning required):

```bash
uvx --from git+https://github.com/allengoldon/federal-register-rulemaking-radar-mcp federal-register-rulemaking-radar-mcp --mcp
```

Or run locally from source (Python 3.9+ standard library only, zero external runtime dependencies):

```bash
python3 -B -m src.main --mcp
```

Or start the Hosted Streamable JSON-RPC 2.0 HTTP MCP server (also auto-enabled on Apify Standby):

```bash
python3 -B -m src.main --mcp-http --http-host 127.0.0.1 --http-port 8080
```

### Claude Desktop / Cursor / Windsurf MCP Config (`uvx`)

```json
{
  "mcpServers": {
    "federal-register-rulemaking-radar": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/allengoldon/federal-register-rulemaking-radar-mcp",
        "federal-register-rulemaking-radar-mcp",
        "--mcp"
      ]
    }
  }
}
```

### Exposed MCP Tools & Resources

- **`search_federal_register`**: Queries `documents.json` (and `agencies.json` / `documents/{document_number}.json`) by agencies (`SEC`, `FDA`, `FTC`, `EPA`, `OFAC`, `TREAS`, `FCC`, `CMS`, `EOP`), document types (`RULE`, `PRORULE`, `NOTICE`, `PRESDOCU`), full-text `query`, `cfr_title`, `significant_only`, `open_comments_only`, and `lookback_days`.
- **`lookup_federal_register_document`**: Fetches and scores a specific Federal Register document by `document_number` via `/api/v1/documents/{document_number}.json`.
- **`list_federal_register_agencies`**: Searches `/api/v1/agencies.json` to discover exact agency slugs and short names.
- **`get_federal_register_brief`**: Generates `FEDERAL_REGISTER_BRIEF.md` executive Markdown brief.
- **`list_federal_register_sources`**: Lists official `federalregister.gov` endpoints, supported document types, flagship agencies, SSRF/Zero-PII controls, and DevPulse Labs ecosystem links.
- **Resources:** `federal-register-radar://sources` and `federal-register-radar://pricing`.

---

## Standalone CLI Usage

```bash
# Monitor SEC, FDA, FTC, EPA, OFAC, FCC, CMS rules & proposed rules with open comment deadlines
python3 -B -m src.main --agencies SEC,FDA,FTC,EPA,OFAC,FCC,CMS --types RULE,PRORULE --open-comments-only --lookback-days 60 --max-output-items 20

# Monitor recent Presidential Executive Orders and export Markdown brief
python3 -B -m src.main \
  --types PRESDOCU \
  --lookback-days 30 \
  --format markdown \
  --output-json ./out/fr_signals.json \
  --output-md ./out/FEDERAL_REGISTER_BRIEF.md

# Direct lookup of a specific Federal Register document number
python3 -B -m src.main --document-numbers 2026-23951,2026-25042
```

---

## Pay-Per-Event (PPE) Pricing

| Event Name | Description | Unit Price (USD) |
| --- | --- | ---: |
| `actor-start` | Charged once when a Federal Register Radar run initializes | `$0.005` |
| `federal-register-query` | Charged per official `www.federalregister.gov` `/documents.json` or `/agencies.json` query | `$0.010` |
| `document-detail-lookup` | Charged per `/api/v1/documents/{document_number}.json` detail lookup | `$0.005` |
| `rulemaking-signal-emitted` | Charged per deduplicated, Zero-PII scrubbed, scored signal emitted | `$0.003` |

Example run (1 search page + 3 detail enrichments + 15 signals emitted):
`0.005 + 0.010 + 3×0.005 + 15×0.003 = $0.075` total.

---

## Example JSON Signal Output

```json
{
  "signal_id": "fr:2026-23951",
  "document_number": "2026-23951",
  "document_type": "Proposed Rule",
  "document_type_code": "PRORULE",
  "title": "Restructuring the Governance and Funding Model of the Consolidated Audit Trail",
  "publication_date": "2026-11-24",
  "effective_on": "2026-11-24",
  "comments_close_on": "2027-01-25",
  "days_until_comments_close": 47,
  "days_until_effective": -15,
  "deadline_status": "comment_open",
  "citation": "91 FR 76034",
  "cfr_citations_summary": "17 CFR 240, 17 CFR 242",
  "docket_ids": ["Release No. 34-106950", "File No. S7-2026-40"],
  "regulation_id_numbers": ["3235-AN54"],
  "agency_names_summary": "SEC (Securities and Exchange Commission)",
  "significant": true,
  "urgency_score": 91.0,
  "urgency_tier": "critical",
  "html_url": "https://www.federalregister.gov/documents/2026/11/24/2026-23951/restructuring-the-governance-and-funding-model-of-the-consolidated-audit-trail",
  "zero_pii_verified": true
}
```
