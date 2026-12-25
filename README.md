# US Federal Register Rulemaking & Executive Order Radar MCP

**Monitor official US Federal Register Final Rules, Proposed Rules, Notices, and Presidential Executive Orders across SEC, FDA, FTC, EPA, OFAC, FCC, and CMS with CFR citations, open comment deadlines, and `0–100` urgency scoring — zero scraping, zero API keys.**

| ☁️ Try Hosted Cloud MCP (24×7) | ⚡ Run Zero-Install via `uvx` | 📄 White-Label RegTech PDF & Kit |
| --- | --- | --- |
| [**Launch on Apify Cloud MCP →**](https://mcp.apify.com/?actors=devpulse_labs/federal-register-rulemaking-radar-mcp)<br>[Apify Store (`devpulse_labs`)](https://apify.com/devpulse_labs/federal-register-rulemaking-radar-mcp) | [**Copy `.vscode/mcp.json` & `uvx` →**](#quick-start-zero-install-uvx--ide-mcp-setup)<br>[GitHub Source](https://github.com/allengoldon/federal-register-rulemaking-radar-mcp) | [**Preview White-Label RegTech PDF (`Cmd/Ctrl+P`) →**](https://allengoldon.github.io/previews/us-regulatory-sec-federal-register-dossier.html)<br>[**Buy US Regulatory Kit ($49/$99)**](https://havsoul.gumroad.com/l/us-regulatory-sec-federal-register-pack) · [**All-Access ($99/$149)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle) |

> **Free Browser Sandboxes, Playbook & CI Gate:** [**Free MCP Client Sandbox Tester**](https://allengoldon.github.io/mcp-client-sandbox-tester/) · [**Free MCP Config Studio**](https://allengoldon.github.io/mcp-config-studio/) · [**MCP Server SSRF & DNS-Pinning Production Guide**](https://allengoldon.github.io/guides/mcp-server-ssrf-dns-pinning-production-guide.html) · [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate)

---

## Live Sample Output (Real Engine JSON + `FEDERAL_REGISTER_BRIEF.md`)

Running `federal-register-rulemaking-radar-mcp` scores US Federal Register rules, Executive Orders, CFR citations, docket IDs, and open comment deadlines in one call:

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

Sample `FEDERAL_REGISTER_BRIEF.md` Rulemaking & Deadline Matrix:

| Tier | Score | Doc # | Type | Agency | CFR Citations | Comment Deadline | Title |
| --- | ---: | --- | --- | --- | --- | --- | --- |
| `CRITICAL` | **91.0** | `2026-23951` | `Proposed Rule` | SEC | `17 CFR 240, 242` | 2027-01-25 (47d) | [Consolidated Audit Trail Governance Restructuring](https://www.federalregister.gov/documents/2026/11/24/2026-23951/restructuring-the-governance-and-funding-model-of-the-consolidated-audit-trail) |

---

## Quick Start: Zero-Install `uvx` & IDE MCP Setup

No third-party dependencies required for CLI or MCP server mode (Python 3.9+ standard library only).

### 1. Run Immediately via `uvx` (Zero Clone)

```bash
# Monitor SEC, FDA, FTC, EPA & OFAC rules with open comment deadlines via uvx
uvx --from git+https://github.com/allengoldon/federal-register-rulemaking-radar-mcp \
  federal-register-rulemaking-radar-mcp \
  --agencies "SEC,FDA,FTC,EPA,OFAC" \
  --open-comments-only \
  --format markdown

# Local CLI run monitoring Presidential Executive Orders & saving FEDERAL_REGISTER_BRIEF.md
python3 -B -m src.main \
  --types PRESDOCU \
  --lookback-days 30 \
  --format markdown \
  --output-json ./out/fr_signals.json \
  --output-md ./out/FEDERAL_REGISTER_BRIEF.md
```

### 2. VS Code (`.vscode/mcp.json`)

```json
{
  "servers": {
    "federal-register-rulemaking-radar": {
      "type": "stdio",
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

### 3. Claude Desktop / Cursor / Windsurf (`mcp.json`)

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

### 4. Hosted Streamable JSON-RPC 2.0 HTTP Mode (`/mcp` & `/health`)

- **One-Click Cloud MCP:** [`https://mcp.apify.com/?actors=devpulse_labs/federal-register-rulemaking-radar-mcp`](https://mcp.apify.com/?actors=devpulse_labs/federal-register-rulemaking-radar-mcp)
- **Local HTTP Server:** `python3 -B -m src.main --mcp-http --http-host 127.0.0.1 --http-port 8080`

---

## Free CLI/MCP vs. Commercial White-Label Kit ($49–$99 / $99–$149 Bundle)

| Capability | Free Open-Source CLI & MCP (MIT) | [US Regulatory Intelligence Kit ($49 Solo / $99 Team)](https://havsoul.gumroad.com/l/us-regulatory-sec-federal-register-pack) | [DevPulse All-Access Bundle ($99 Solo / $149 Team)](https://havsoul.gumroad.com/l/devpulse-all-access-bundle) |
| --- | :---: | :---: | :---: |
| Live Federal Register rules, EOs, CFR citations & comment deadlines JSON + MD | ✅ | ✅ | ✅ |
| `uvx` Stdio MCP + Hosted HTTP `/mcp` Server | ✅ | ✅ | ✅ |
| **White-label print/PDF US Regulatory Compliance Dossier** ([Live Preview](https://allengoldon.github.io/previews/us-regulatory-sec-federal-register-dossier.html)) | — | ✅ | ✅ |
| **Unified SEC EDGAR 8-K/13F + Federal Register + OFAC KYB Alert Pipelines** | — | ✅ | ✅ |
| **Multi-Agency Deadline Playbooks + Apify MCP Bridge Scripts** | — | ✅ | ✅ |
| **All 10+ RegTech, DevSecOps, AI FinOps, GEO/SEO & MCP Starter Kits (Save 60%+)** | — | — | ✅ |
| **Pricing Model** | Free (MIT) / Pay-Per-Event on Apify | **One-time purchase (Zero SaaS lock-in)** | **One-time purchase (All future v1.x updates)** |

---

## Key Capabilities

- **100% Official Unauthenticated US Federal Register JSON APIs:**
  - **Documents Search API:** `https://www.federalregister.gov/api/v1/documents.json` (`RULE`, `PRORULE`, `NOTICE`, `PRESDOCU`, agency slugs, CFR titles, EO 12866 significance, open comment deadlines, full-text search).
  - **Document Detail Lookup API:** `https://www.federalregister.gov/api/v1/documents/{document_number}.json` (dockets, RINs, Regulations.gov links, CFR references, effective dates, comment closing dates, Executive Order numbers).
  - **Agencies Directory API:** `https://www.federalregister.gov/api/v1/agencies.json` (470+ federal agencies resolved by acronym, slug, or keyword).
- **0–100 Regulatory Urgency & Comment Deadline Scoring:** Ranks documents by type (`Executive Order`, `Final Rule`, `Proposed Rule`, `Notice`), days until `comments_close_on` and `effective_on`, EO 12866 `significant` flag, CFR citations, docket/RIN presence, and recency (`critical >= 85`, `high >= 70`, `medium >= 50`, `low < 50`).
- **DNS-Pinned SSRF Allowlist, Rate Spacing & Zero-PII Scrubbing:** Restricts HTTPS port `443` strictly to `www.federalregister.gov` and `federalregister.gov`, pins validated public IPs, enforces `<= 8 req/s` spacing with `Retry-After` backoff, caps bounded decompression at `32 MiB`, and scrubs incidental emails, phones, SSNs, and ZIP+4 codes while preserving document numbers and CFR citations.

---

## Pay-Per-Event (PPE) Pricing & MCP Interface

| Event Name | Description | Unit Price (USD) |
| --- | --- | ---: |
| `actor-start` | Charged once when a Federal Register Radar run initializes | `$0.005` |
| `federal-register-query` | Charged per official `www.federalregister.gov` `/documents.json` or `/agencies.json` query | `$0.010` |
| `document-detail-lookup` | Charged per `/api/v1/documents/{document_number}.json` detail lookup | `$0.005` |
| `rulemaking-signal-emitted` | Charged per deduplicated, Zero-PII scrubbed, scored signal emitted | `$0.003` |

Example run (1 search page + 3 detail enrichments + 15 signals emitted): `$0.005 + $0.010 + 3 × $0.005 + 15 × $0.003 = $0.075`.

- **Tools:** `search_federal_register`, `lookup_federal_register_document`, `list_federal_register_agencies`, `get_federal_register_brief`, `list_federal_register_sources`
- **Resources:** `federal-register-radar://sources`, `federal-register-radar://pricing`
- **Output Artifacts:** Apify Dataset (`items`), Key-Value Store `OUTPUT`, Key-Value Store `FEDERAL_REGISTER_BRIEF.md`.

### Companion US Regulatory & Compliance Radars

- [**SEC EDGAR 8-K, 10-K, 13F, Form 4 & XBRL Radar MCP**](https://github.com/allengoldon/sec-edgar-13f-8k-radar-mcp) ([Hosted MCP](https://mcp.apify.com/?actors=devpulse_labs/sec-edgar-13f-8k-radar-mcp))
- [**OFAC Sanctions, BIS & Trade KYB Screening Radar MCP**](https://github.com/allengoldon/ofac-sanctions-kyb-radar-mcp) ([Hosted MCP](https://mcp.apify.com/?actors=devpulse_labs/ofac-sanctions-kyb-radar-mcp))

---

## Testing

```bash
python3 -B -m unittest discover -s tests -p "test_*.py" -v
```

---

## Upgrade to Executive RegTech Briefs, CI/CD PR Gates & 24×7 Hosted MCP

- **Vertical Toolkit:** [**US Regulatory Intelligence Kit ($49 Solo / $99 Team)**](https://havsoul.gumroad.com/l/us-regulatory-sec-federal-register-pack) — Printable white-label RegTech HTML/PDF dossier ([**Live Preview**](https://allengoldon.github.io/previews/us-regulatory-sec-federal-register-dossier.html) — press `Cmd/Ctrl+P` to test PDF export), SEC EDGAR + Federal Register + OFAC compliance pipelines, and Apify MCP bridge scripts.
- **Full 10-in-1 Engineering, RegTech, FinOps, GEO & DevSecOps Suite (Save 60%+):** Unlock [**DevPulse All-Access Bundle ($99 Solo / $149 Team)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle).
- **Free Interactive Browser Sandboxes:** [**MCP Client Sandbox Tester**](https://allengoldon.github.io/mcp-client-sandbox-tester/) · [**MCP Config Studio**](https://allengoldon.github.io/mcp-config-studio/).
- **Automated GitHub CI/CD PR Blocking Gate:** Install [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate) ([Source](https://github.com/allengoldon/devpulse-ai-ready-pr-gate)).
- **24×7 Hosted Cloud MCP & Apify Store:** Schedule recurring agency rulemaking checks on [Apify Store (`devpulse_labs/federal-register-rulemaking-radar-mcp`)](https://apify.com/devpulse_labs/federal-register-rulemaking-radar-mcp) or wire Claude Desktop, Cursor, and Windsurf directly to [`https://mcp.apify.com/?actors=devpulse_labs/federal-register-rulemaking-radar-mcp`](https://mcp.apify.com/?actors=devpulse_labs/federal-register-rulemaking-radar-mcp) · [GitHub Source](https://github.com/allengoldon/federal-register-rulemaking-radar-mcp).
