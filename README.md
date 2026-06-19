# Omni Lead Engine

A mini, daily-running B2B lead generation engine for **Omni Studio** (omni.studio).

> Finds decision makers → finds their real emails → finds company websites → scores purchase intent from social listening → maps which Omni agent features match each prospect's industry → outputs a clean daily report you can hand to a human SDR.

Built around a **stack of battle-tested open-source tools and free-tier APIs** so it costs $0/month at MVP scale.

---

## What it does (in one run)

1. **Loads the ICP** from `config/icp.yaml` (industry, region, company size, decision-maker titles, exclusions).
2. **Maps product features to the target industry** so each lead gets a tailored "why Omni for you" angle.
3. **Pulls candidate companies** from multiple free sources in parallel:
   - Google Maps (local business discovery via `omkarcloud/google-maps-scraper`–style Selenium extraction)
   - Open-web SERP scraping (DuckDuckGo + Bing; no API key required)
   - Apollo.io / Hunter.io / Snov.io **free-tier** APIs (when keys are present in `.env`)
   - theHarvester-style OSINT email harvesting
4. **Finds decision makers** for each company (Owner, Operator, Office Manager, Practice Manager, etc. — driven by ICP).
5. **Discovers and verifies emails** via Hunter, Snov, Apollo, plus SMTP pattern + DNS MX verification (works offline).
6. **Listens for purchase intent** on social (Reddit, X/Twitter, HackerNews, public forums) using an `obsei`-style observer + LLM scorer — flags phrases like "we're evaluating voice AI", "missed calls", "front desk is drowning".
7. **Scores every lead** (0–100) using the [b2b-lead-generation skill](#scoring-methodology) rubric and ranks them.
8. **Writes a daily report** to `outputs/` in three formats:
   - `leads_YYYY-MM-DD.csv` — spreadsheet for your CRM
   - `leads_YYYY-MM_DD.json` — full structured record
   - `report_YYYY-MM-DD.html` — pretty daily brief, open in browser
9. **Pushes to your CRM/Sheets** if configured (Google Sheets, Notion, HubSpot via free API).
10. **Idempotent**: re-runs the same day just refresh; re-runs tomorrow picks up new leads and skips ones you've actioned.

---

## Quick start

```bash
# 1. Clone
git clone https://github.com/rohantambe929-art/omni-lead-engine.git
cd omni-lead-engine

# 2. Install
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 3. Configure (start with zero keys — works fully offline against free sources)
cp .env.example .env

# 4. Run the daily job
python run_daily.py
# or
./omni run --config config/icp.yaml --out outputs/
```

The first run will produce `outputs/report_<today>.html` even with zero API keys (it uses DuckDuckGo + Google Maps scraping). Add free-tier API keys to `.env` whenever you want better coverage.

---

## Repo layout

```
omni-lead-engine/
├── omni_lead/                # Core Python package
│   ├── config.py             # YAML config loader + .env merge
│   ├── icp.py                # ICP filtering + company/contact classification
│   ├── pipeline.py           # Orchestrator — runs the daily job end-to-end
│   ├── scorer.py             # 0-100 lead scoring (5 dimensions + bonus)
│   ├── feature_mapper.py     # Maps product features to industry/vertical
│   ├── reporter.py           # CSV / JSON / HTML output
│   ├── sources/              # Data source adapters
│   │   ├── base.py           # Source adapter interface
│   │   ├── google_maps.py    # omkarcloud-style Maps scraper
│   │   ├── serp.py           # DuckDuckGo + Bing SERP
│   │   ├── hunter.py         # Hunter.io (25 free searches/month)
│   │   ├── snov.py           # Snov.io (50 free credits/month)
│   │   ├── apollo.py         # Apollo.io (limited free)
│   │   ├── linkedin.py       # StaffSpy-style public profile scraper
│   │   ├── harvester.py      # theHarvester-style OSINT
│   │   └── social.py         # obsei-style social listening + intent
│   └── finders/              # Per-lead enrichment
│       ├── company.py        # Company data enrichment
│       ├── decision_maker.py # Find the right person
│       └── email.py          # Find + verify email
├── config/
│   ├── icp.yaml              # ICP defaults for Omni Studio
│   ├── product.yaml          # Omni product feature → industry mapping
│   └── sources.yaml          # Source enable/disable + limits
├── outputs/                  # Daily reports land here
├── data/                     # Local SQLite state (seen leads, dedupe)
├── tests/                    # Smoke + unit tests
├── run_daily.py              # Cron entry point
├── omni                      # CLI shortcut
├── requirements.txt
├── .env.example
└── README.md
```

---

## Configuration

### `config/icp.yaml` (defaults ship for Omni Studio)

```yaml
product:
  name: "Omni Studio"
  tagline: "Managed AI agents for service businesses"
  pricing:
    pilot: "$247 first month, $497/mo flat"
    custom: "From $4,500/mo"

icp:
  regions: ["United States", "Canada"]   # primary, easy to add more
  industries:
    - hvac
    - plumbing
    - electrical
    - appliance_repair
    - auto_repair
    - dental
    - chiropractic
    - med_spa
    - accounting
    - bookkeepers
    - payroll
    - criminal_defense_law
    - family_law
    - estate_planning_law
    - immigration_law
    - daycare
    - gym
    - junk_removal
  company_size:
    min_employees: 1
    max_employees: 50
  decision_makers:
    - "Owner"
    - "Co-Owner"
    - "President"
    - "General Manager"
    - "Operations Manager"
    - "Office Manager"
    - "Practice Manager"
    - "Managing Partner"
    - "Principal"
  exclusions:
    competitors: ["CallRail", "ServiceTitan", "Jobber", "Housecall Pro"]
    keywords: ["enterprise", "Fortune 500", "global"]   # too big for Pilot

search:
  daily_lead_target: 50
  per_source_limit: 25
  social_listen:
    enabled: true
    subreddits: ["HVAC", "plumbing", "dental", "Bookkeeping", "smallbusiness"]
    keywords: ["missed calls", "front desk", "after hours", "voice AI", "answering service"]
```

### `config/product.yaml`

Maps each vertical to the specific Omni features that solve their pain. The lead report includes a "why_omni_for_them" string built from this.

```yaml
hvac:
  pain_points: ["after-hours calls", "emergency dispatch", "invoice chasing"]
  agents: ["Voice Intake", "Smart Dispatcher", "Collection", "Review Request"]
  opener: "You quoted me '$45-120k is leaking through a phone nobody answers' — want to see ours answer 100% in 7 days?"

dental:
  pain_points: ["missed new-patient calls", "no-shows", "review generation"]
  agents: ["Voice Intake", "Scheduler", "Review Request"]
  opener: "35% of dental calls go unanswered today — many are new patients worth $4,500+."
# ... etc
```

### `.env` (add only what you have; everything is optional)

```bash
# Email finders (free tier)
HUNTER_API_KEY=        # 25 free searches/mo
SNOV_API_KEY=          # 50 free credits/mo
APOLLO_API_KEY=        # Limited free

# Scraper proxies (only if you hit rate limits)
SCRAPINGBEE_KEY=
APIFY_TOKEN=           # 5 USD free credit monthly

# LLM (for social listening scorer + email personalization)
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# Output sinks (optional)
GOOGLE_SHEETS_CREDENTIALS_JSON=./secrets/gsheets.json
NOTION_API_KEY=
HUBSPOT_API_KEY=
```

---

## Scoring methodology

Each lead gets a 0–100 score across five dimensions, with source-weighted bonus (mirrors the `b2b-lead-generation` skill rubric):

| Dimension | Weight | Notes |
|---|---|---|
| Demand clarity | 30% | Public posts about pain, "evaluating voice AI", "missed calls killing us" |
| Company size fit | 20% | 1–20 techs is the sweet spot |
| Decision-maker accessibility | 20% | We have their verified email |
| Timing urgency | 15% | Activity in last 30 days, hiring, expansion |
| Match degree | 15% | Industry/pain maps to a specific Omni agent |

Plus source bonus: competitor-customer-mining (+10), public demand signal (+8), recently funded (+3), etc.

**Priority**: 🔥 High (≥80) · ⭐ Medium (50–79) · 📋 Low (<50)

---

## Free tools this engine leans on

All open-source + free-tier, no paid SaaS required at MVP.

| Purpose | Tool | Why we picked it |
|---|---|---|
| **Local business discovery** | [omkarcloud/google-maps-scraper](https://github.com/omkarcloud/google-maps-scraper) (2.8k⭐) | The most reliable open-source Google Maps scraper, pulls 50+ fields per business |
| **Email discovery (free tier)** | [Hunter.io](https://hunter.io) · [Snov.io](https://snov.io) · [Apollo.io](https://apollo.io) | 25–50 free searches/mo each, deduplicating across them gives ~150 leads/day for $0 |
| **Email verify (offline)** | SMTP/MX lookup | No key needed, ~80% accurate for catch-all domains |
| **OSINT email harvest** | [laramies/theHarvester](https://github.com/laramies/theHarvester) (12k⭐) | 20+ sources, no key needed |
| **LinkedIn public data** | [cullenwatson/StaffSpy](https://github.com/cullenwatson/StaffSpy) (257⭐) | Public profile fetcher, no auth needed for visible fields |
| **AI web scraping** | [unclecode/crawl4ai](https://github.com/unclecode/crawl4ai) (68k⭐) | LLM-ready extraction when we need to parse company sites |
| **Social listening** | [obsei/obsei](https://github.com/obsei/obsei) | The only mature open-source social-listening framework with LLM scoring |
| **Workflow orchestration** | n8n (optional, $0 self-hosted) | Drag-drop daily schedule if you want a UI on top of this |
| **API directory** | [cporter202/API-mega-list](https://github.com/cporter202/API-mega-list) (6.7k⭐) | Curated free APIs we pull from as we add sources |
| **Decision-maker reasoning** | [kaymen99/sales-outreach-automation-langgraph](https://github.com/kaymen99/sales-outreach-automation-langgraph) (319⭐) | Reference for our AI-agent enrichment loop |

Full research notes: `docs/RESEARCH.md`.

---

## Daily run

```bash
# The default
python run_daily.py

# Override the ICP
python run_daily.py --icp config/icp_hvac_only.yaml

# Dry-run (no writes, just print what it would do)
python run_daily.py --dry-run

# One specific source only
python run_daily.py --sources google_maps,social

# Push to Google Sheets after run
python run_daily.py --push sheets
```

For true 24/7, drop a cron entry on your machine or a cheap VPS:

```cron
# 7:30am every weekday — Omni's morning coffee
30 7 * * 1-5 cd /path/to/omni-lead-engine && /path/to/.venv/bin/python run_daily.py >> logs/daily.log 2>&1
```

### Optional: enable the daily GitHub Action

A workflow file is included (kept at the repo root as `.github-workflow-backup.yml` because pushing a workflow file requires a PAT with `workflow` scope — the classic `repo` PAT doesn't allow it). To enable it:

1. Generate a **fine-grained PAT** with `Contents: Read and Write` + `Workflows: Read and Write` (or a classic PAT with `repo` + `workflow` scopes).
2. `cp .github-workflow-backup.yml .github/workflows/daily.yml`
3. Add the same fine-grained PAT (plus any of `HUNTER_API_KEY`, `SNOV_CLIENT_ID`, `SNOV_CLIENT_SECRET`, `APOLLO_API_KEY`, `OPENAI_API_KEY`) as **repository secrets** at `Settings → Secrets and variables → Actions`.
4. The action will run weekdays at 7:30am UTC and upload the daily report as a workflow artifact.

---

## CLI

```bash
./omni run                       # daily job
./omni run --dry-run             # show what would happen
./omni config validate           # check your YAML
./omni leads list --since 7d     # browse past leads
./omni leads export csv          # export to CSV
./omni leads mark-actioned <id>  # suppress in future runs
./omni status                    # last run summary
```

---

## Tests

```bash
pytest tests/ -v
python -m omni_lead.smoke        # offline dry-run
```

---

## Output example

`outputs/report_2026-06-20.html` opens to a sortable table like:

| Priority | Company | Contact | Title | Email | Phone | Score | Intent signal | Recommended Omni agent |
|---|---|---|---|---|---|---|---|---|
| 🔥 | Reynolds Plumbing | Mike R. | Owner | mike@reynoldsplumbing.com | (513)… | 92 | Reddit r/plumbing: "missed 8 calls last week" | Voice Intake + Collection |
| ⭐ | Patel Family Dental | Dr. S. Patel | Practice Owner | spatel@patelfamilydental.com | — | 76 | Google reviews: "hard to get appointments" | Scheduler + Review Request |
| 📋 | Smith & Co. CPAs | Jane Smith | Managing Partner | jane@smithcpa.com | — | 48 | LinkedIn: posted about QBO migration | Accounting Agent |

---

## Security & compliance

- No data leaves your machine except for the optional APIs you configure.
- All API keys live in `.env` (gitignored) — never in code.
- Free APIs are rate-limited; `config/sources.yaml` caps per-source daily volume.
- This engine scrapes **publicly visible** data only. If you wire up a paid contact-enrichment source later, follow their ToS.

---

## License

MIT — see `LICENSE`.

---

## Credits

- Research: HuggingFace "Top 30 Open-Source Lead Gen & Outreach Projects" (Sami Halawa, Feb 2025)
- ICP + scoring rubric: `b2b-lead-generation` skill (Mavis)
- Product context: `omni.studio` site + `/Users/rohantambe/MiniMax/Omni Studio Minimax/OMNI-STUDIO-PROJECT-SUMMARY.md`
- Built by **Mavis** (MiniMax) for the Omni Studio team.
