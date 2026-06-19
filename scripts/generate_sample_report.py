#!/usr/bin/env python3
"""Generate a sample daily report (mock data) so the user can preview output."""

import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from omni_lead.config import load_config  # noqa: E402
from omni_lead.feature_mapper import map_features  # noqa: E402
from omni_lead.icp import score_company_against_icp  # noqa: E402
from omni_lead.reporter import write_csv, write_html, write_json  # noqa: E402
from omni_lead.scorer import score_lead  # noqa: E402


SAMPLE_LEADS = [
    {
        "company_name": "Apex HVAC Services",
        "website": "https://apexhvacservices.com",
        "domain": "apexhvacservices.com",
        "address": "4521 Reading Rd, Cincinnati, OH",
        "industry_key": "hvac",
        "industry_label": "HVAC & Home Services",
        "employee_count": 8,
        "source": "apollo",
        "contact_name": "Tom Mueller",
        "contact_title": "Owner",
        "contact_email": "tom@apexhvacservices.com",
        "contact_phone": "+1-513-555-0142",
        "contact_linkedin": "https://linkedin.com/in/tom-mueller-hvac",
        "email_status": "ok",
        "decision_maker_title_match": True,
        "intent_signals": [
            {
                "text": "We missed 8 after-hours calls last week alone. Considering an answering service but worried about quality.",
                "url": "https://reddit.com/r/HVAC/comments/sample1",
                "author": "hvactech_cinci",
                "matched_keywords": ["missed calls", "after hours", "answering service"],
                "intent_score": 0.92,
            },
            {
                "text": "Anyone using AI for after-hours dispatch? Tired of paying techs to be on call when only 1 in 6 calls is real.",
                "url": "https://news.ycombinator.com/item?id=mock1",
                "author": "dispatch_sufferer",
                "matched_keywords": ["after hours", "dispatch", "AI"],
                "intent_score": 0.85,
            },
        ],
    },
    {
        "company_name": "Patel Family Dental",
        "website": "https://patelfamilydental.com",
        "domain": "patelfamilydental.com",
        "address": "892 Mission St, San Francisco, CA",
        "industry_key": "dental",
        "industry_label": "Dental Practice",
        "employee_count": 12,
        "source": "hunter",
        "contact_name": "Dr. S. Patel",
        "contact_title": "Practice Owner",
        "contact_email": "spatel@patelfamilydental.com",
        "contact_phone": "+1-415-555-0177",
        "contact_linkedin": "https://linkedin.com/in/dr-patel-dds",
        "email_status": "ok",
        "decision_maker_title_match": True,
        "intent_signals": [
            {
                "text": "Front desk is drowning — we lost 3 new patients last week because nobody picked up at lunch.",
                "url": "https://reddit.com/r/Dentistry/comments/sample2",
                "author": "dds_practice_owner",
                "matched_keywords": ["front desk", "new patients", "lunch"],
                "intent_score": 0.88,
            },
        ],
    },
    {
        "company_name": "Reynolds Plumbing",
        "website": "https://reynoldsplumbing.com",
        "domain": "reynoldsplumbing.com",
        "address": "1247 W 8th St, Cincinnati, OH",
        "industry_key": "plumbing",
        "industry_label": "Plumbing",
        "employee_count": 6,
        "source": "google_maps",
        "contact_name": "Mike R.",
        "contact_title": "Owner",
        "contact_email": "mike@reynoldsplumbing.com",
        "contact_phone": "+1-513-555-0288",
        "contact_linkedin": None,
        "email_status": "catch_all",
        "decision_maker_title_match": True,
        "intent_signals": [],
    },
    {
        "company_name": "Smith & Co. CPAs",
        "website": "https://smithcpa.com",
        "domain": "smithcpa.com",
        "address": "Pittsburgh, PA",
        "industry_key": "accounting",
        "industry_label": "Accounting & Bookkeeping",
        "employee_count": 14,
        "source": "linkedin_staffspy",
        "contact_name": "Jane Smith",
        "contact_title": "Managing Partner",
        "contact_email": "jane@smithcpa.com",
        "contact_phone": None,
        "contact_linkedin": "https://linkedin.com/in/jane-smith-cpa",
        "email_status": "ok",
        "decision_maker_title_match": True,
        "intent_signals": [
            {
                "text": "Just migrated to QBO Advanced — looking for an AI to triage the inbox during tax season.",
                "url": "https://reddit.com/r/Bookkeeping/comments/sample3",
                "author": "cpa_jane",
                "matched_keywords": ["AI", "triage", "inbox"],
                "intent_score": 0.78,
            },
        ],
    },
    {
        "company_name": "Bayside Family Law",
        "website": "https://baysidefamilylaw.com",
        "domain": "baysidefamilylaw.com",
        "address": "Tampa, FL",
        "industry_key": "family_law",
        "industry_label": "Family Law",
        "employee_count": 9,
        "source": "apollo",
        "contact_name": "Karen Whitfield",
        "contact_title": "Managing Partner",
        "contact_email": "karen@baysidefamilylaw.com",
        "contact_phone": "+1-813-555-0199",
        "contact_linkedin": "https://linkedin.com/in/kwhitfield-esq",
        "email_status": "ok",
        "decision_maker_title_match": True,
        "intent_signals": [
            {
                "text": "If we don't pick up in 5 minutes, that potential client has already called the next firm.",
                "url": "https://reddit.com/r/LawFirm/comments/sample4",
                "author": "fl_family_attorney",
                "matched_keywords": ["5 minutes", "client", "call"],
                "intent_score": 0.81,
            },
        ],
    },
    {
        "company_name": "Greenway Chiropractic",
        "website": "https://greenwaychiro.com",
        "domain": "greenwaychiro.com",
        "address": "Austin, TX",
        "industry_key": "chiropractic",
        "industry_label": "Chiropractic",
        "employee_count": 4,
        "source": "hunter",
        "contact_name": "Dr. R. Greenway",
        "contact_title": "Practice Owner",
        "contact_email": "drgreenway@greenwaychiro.com",
        "contact_phone": None,
        "contact_linkedin": None,
        "email_status": "ok",
        "decision_maker_title_match": True,
        "intent_signals": [],
    },
    {
        "company_name": "Luxe Med Spa",
        "website": "https://luxemedspa.com",
        "domain": "luxemedspa.com",
        "address": "Beverly Hills, CA",
        "industry_key": "med_spa",
        "industry_label": "Med Spa",
        "employee_count": 11,
        "source": "google_maps",
        "contact_name": "Sophie M.",
        "contact_title": "Owner",
        "contact_email": "sophie@luxemedspa.com",
        "contact_phone": "+1-310-555-0166",
        "contact_linkedin": None,
        "email_status": "catch_all",
        "decision_maker_title_match": True,
        "intent_signals": [],
    },
    {
        "company_name": "Daybright Childcare",
        "website": "https://daybrightchildcare.com",
        "domain": "daybrightchildcare.com",
        "address": "Denver, CO",
        "industry_key": "daycare",
        "industry_label": "Daycare / Childcare",
        "employee_count": 18,
        "source": "google_maps",
        "contact_name": "L. Park",
        "contact_title": "Director",
        "contact_email": "lpark@daybrightchildcare.com",
        "contact_phone": "+1-303-555-0123",
        "contact_linkedin": None,
        "email_status": "ok",
        "decision_maker_title_match": True,
        "intent_signals": [],
    },
]


def main() -> int:
    cfg = load_config()
    out_dir = HERE / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    leads = []
    for raw in SAMPLE_LEADS:
        fm = map_features(raw["industry_key"], cfg)
        raw["description"] = f"{raw['industry_label']} practice. Sampled for the preview report."
        raw["icp_reasons"] = [f"industry_match:{raw['industry_key']}", "size_in_range", f"region_match:US"]
        raw["recommended_agents"] = fm["recommended_agents"]
        raw["why_omni"] = " · ".join(fm["pain_points"][:3])
        raw["opener"] = fm["opener"]
        raw["first_seen"] = datetime.now(timezone.utc).isoformat()
        raw["last_seen"] = datetime.now(timezone.utc).isoformat()
        sc = score_lead(raw)
        raw["score"] = sc.total
        raw["priority"] = sc.priority
        raw["score_breakdown"] = sc.to_dict()
        leads.append(raw)

    leads.sort(key=lambda l: l["score"], reverse=True)
    for i, l in enumerate(leads, start=1):
        l["rank"] = i

    today = datetime.now().strftime("%Y-%m-%d")
    write_csv(leads, out_dir / f"sample_leads_{today}.csv")
    write_json(leads, out_dir / f"sample_leads_{today}.json")
    write_html(leads, out_dir / f"sample_report_{today}.html",
               title="Omni Lead Engine — Sample Daily Report (preview)")

    print(f"Wrote 3 sample files to {out_dir}/")
    for f in sorted(out_dir.iterdir()):
        if f.name.startswith("sample_"):
            print(f"  {f.name}  ({f.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
