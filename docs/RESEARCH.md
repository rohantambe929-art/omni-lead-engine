# Omni Lead Engine — research notes

> Source of truth for the tool/architecture choices in this repo. Compiled by Mavis on 2026-06-20 from public sources. No paid tools required at MVP.

## 1. Decision-maker email finders (free tier)

| Service | Free quota | Quality | Verdict |
|---|---|---|---|
| **Hunter.io** | 25 searches/mo | High | Best for pattern-based "find all emails at company" |
| **Snov.io** | 50 credits/mo | High | Best for single name+domain lookup |
| **Apollo.io** | 10k leads/yr (limited) | Highest | Best for full contact card with phone+title |
| **Aeroleads** | 100 credits/mo | Medium | Backup |
| **Contact-out** | 100/mo | Medium | Backup |

**Strategy**: Query all three in priority order (Apollo → Hunter → Snov), dedupe by email, verify via SMTP MX, ship.

## 2. Local-business discovery

| Tool | Stars | Last update | Notes |
|---|---|---|---|
| [omkarcloud/google-maps-scraper](https://github.com/omkarcloud/google-maps-scraper) | 2.8k | 2026-06 | **Primary**. Python + Selenium, pulls 50+ fields, 120 results in 2min |
| [gosom/google-maps-scraper](https://github.com/gosom/google-maps-scraper) | 1.2k | recent | Go-based, anti-CAPTCHA support, good fallback |
| [Apify actors](https://apify.com/store) | many | active | Pay-per-result, $1.50–$4 / 1k, use only as a paid fallback |

**Verdict**: omkarcloud primary, gosom fallback. Both run as CLI subprocesses, no API key.

## 3. LinkedIn data

| Tool | Approach | Risk |
|---|---|---|
| [cullenwatson/StaffSpy](https://github.com/cullenwatson/StaffSpy) (257⭐) | Library, public profiles, no auth | Low (public only) |
| [joshiayush/inb](https://github.com/joshiayush/inb) (87⭐) | Cookie-based automation | High (ToS) |
| Apify "get-leads/linkedin-scraper" | Hosted, $4/1k | Medium |
| HarvestAPI | Hosted | Medium |

**Verdict**: StaffSpy for initial discovery. Don't auto-message — fetch + drop into a human-review queue.

## 4. AI web scraping

| Tool | Stars | Use |
|---|---|---|
| [unclecode/crawl4ai](https://github.com/unclecode/crawl4ai) | 68k | LLM-ready output, fast, free |
| Apify SDK + Crawlee | many | When we need proxy rotation |
| Playwright (Microsoft) | many | Default for anything JS-heavy |

**Verdict**: Crawl4AI for company-about-page extraction; Playwright for everything else.

## 5. OSINT

| Tool | Stars | Notes |
|---|---|---|
| [laramies/theHarvester](https://github.com/laramies/theHarvester) | 12k | Emails + subdomains from 20+ public sources, no key |
| SpiderFoot | 12k | Wider attack-surface, we only use the public-data module |

**Verdict**: theHarvester as a CLI subprocess; it does the multi-source crawling better than we'd write ourselves.

## 6. Social listening for purchase intent

| Tool | Approach | Notes |
|---|---|---|
| [obsei/obsei](https://github.com/obsei/obsei) | Python framework | Twitter, Reddit, FB, app store reviews, news |
| Brand24 / Brandwatch | Paid SaaS | Not used (paid) |
| Custom Reddit + HN scraper | DIY | Cheaper, what we ship by default |
| [HasData/social-listening-tool](https://github.com/HasData/social-listening-tool) | New | Tracks Google, IG, FB, TikTok, Reddit, X |

**Verdict**: Custom Reddit + HackerNews + (optional) X scraper by default; Obsei if user wants more sources. LLM scores posts for intent signal "we're evaluating voice AI / missed calls killing us".

## 7. Workflow orchestration (optional UI)

| Tool | Notes |
|---|---|
| [n8n](https://github.com/n8n-io/n8n) (43.7k⭐) | Best free Zapier alternative. Pre-built templates for LinkedIn outreach, lead enrichment, GPT-3 enrichment |
| Apache Airflow | Overkill |
| Plain cron | Our default — keeps it minimal |

**Verdict**: Plain `cron` + `run_daily.py`. If the user wants a UI, add an n8n workflow that wraps the same script.

## 8. AI agent for enrichment (reference patterns)

- [kaymen99/sales-outreach-automation-langgraph](https://github.com/kaymen99/sales-outreach-automation-langgraph) (319⭐) — LangGraph-based research + outreach agent. Reference for our per-company enrichment loop.
- [iPythoning/b2b-sdr-agent-template](https://github.com/iPythoning/b2b-sdr-agent-template) (121⭐) — 10-stage sales pipeline, multi-channel. Reference for stage-by-stage output.
- [Othmane-Khadri/YALC-the-GTM-operating-system](https://github.com/Othmane-Khadri/YALC-the-GTM-operating-system) (237⭐) — Open-source Clay alternative. Reference for waterfallem enrichment.

## 9. API directory

- [cporter202/API-mega-list](https://github.com/cporter202/API-mega-list) (6.7k⭐) — The single best curated free-API list. Used as our source-of-truth when adding new sources.

## 10. Anti-patterns (what we explicitly DO NOT use)

- LinkedIn cookie-based automation → ToS risk, account ban risk
- Scraping behind login walls → legal grey zone
- Any tool that requires monthly SaaS to operate the daily job → breaks the "free at MVP" promise
- PhantomBuster / generic LinkedIn bots → banned often, expensive at scale

## 11. Final architecture (this repo)

```
Daily run flow (no paid tools):
┌──────────────────────────────────────────────────────────────┐
│  1. Load ICP + product-feature map (YAML)                    │
│  2. For each industry in ICP:                                │
│     a. Google Maps scrape (omkarcloud binary)                │
│     b. theHarvester pass for emails+domains                 │
│     c. DuckDuckGo SERP for "industry + city"                │
│  3. Enrich each company (crawl4ai → about page)             │
│  4. For each company, find decision makers:                  │
│     a. StaffSpy public LinkedIn lookup                      │
│     b. Apollo.io / Hunter.io / Snov.io (if keys present)    │
│  5. Find+verify emails:                                     │
│     a. Pattern guess (first.last, f.last…)                  │
│     b. SMTP MX verify                                       │
│     c. Free APIs as secondary                               │
│  6. Social-listening intent pass (Reddit + HN + X)          │
│  7. Score (5-dim + bonus)                                   │
│  8. Map features (product.yaml)                              │
│  9. Dedup vs SQLite state                                   │
│ 10. Render CSV / JSON / HTML                                 │
│ 11. (Optional) Push to Sheets / Notion / HubSpot             │
└──────────────────────────────────────────────────────────────┘
```

Total daily runtime: ~10–25 minutes for 50–100 leads on a MacBook. Fully local, no servers.

---

## 12. Sources

- HuggingFace blog, "Autonomous Lead Generation & Outreach – Top 30 Open-Source Projects", Sami Halawa, Feb 27 2025 — <https://huggingface.co/blog/samihalawa/automating-lead-generation-with-ai>
- GitHub topics `lead-generation` (1,484 repos), `b2b-data`, `social-listening`
- Vendor docs: hunter.io, snov.io, apollo.io, omkarcloud, gosom, theHarvester, StaffSpy, obsei, crawl4ai, n8n
- Internal: `b2b-lead-generation` skill rubric
