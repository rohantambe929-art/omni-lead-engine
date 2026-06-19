"""Main pipeline — runs the daily job end-to-end.

1. Load config
2. For each industry in ICP:
   a. Search across enabled sources
   b. Dedupe
   c. ICP-match
   d. Enrich (company, decision maker, email)
   e. Social-listening attach
   f. Score
3. Sort, dedup against state, write outputs
"""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from . import reporter
from .config import Config, load_config
from .feature_mapper import map_features
from .finders import company as find_company
from .finders import decision_maker as find_dm
from .finders import email as find_email
from .icp import score_company_against_icp
from .scorer import score_lead
from .sources import SourceHit, dedupe_by_domain
from .sources.apollo import ApolloSource
from .sources.google_maps import GoogleMapsSource
from .sources.harvester import HarvesterSource
from .sources.hunter import HunterSource
from .sources.linkedin import LinkedInSource
from .sources.serp import SerpSource
from .sources.snov import SnovSource
from .sources.social import SocialSource

log = logging.getLogger("omni_lead.pipeline")


def _all_sources(config: Config) -> List:
    return [
        GoogleMapsSource(config),
        SerpSource(config),
        HarvesterSource(config),
        LinkedInSource(config),
        HunterSource(config),
        SnovSource(config),
        ApolloSource(config),
        SocialSource(config),
    ]


def _search_one(
    source,
    industry: Dict,
    region: str,
    per_query_limit: int,
) -> List[SourceHit]:
    try:
        return source.search(
            industry_key=industry["key"],
            industry_label=industry.get("label", industry["key"]),
            region=region,
            per_query_limit=per_query_limit,
        )
    except Exception as e:  # noqa: BLE001
        log.warning("[%s] %s search failed: %s", source.name, industry["key"], e)
        return []


def _domain_of(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    try:
        host = urlparse(url if url.startswith("http") else "https://" + url).netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        return host or None
    except Exception:
        return None


def _enrich_hit(hit: SourceHit, industry: Dict, config: Config, social_signals: Dict[str, List]) -> Dict[str, Any]:
    """Enrich a single SourceHit into a scored lead dict."""
    company_name = hit.company_name or ""
    if not company_name or company_name.startswith("[social-intent"):
        return {}
    description = hit.description or ""
    categories = hit.categories or []
    address = hit.address or ""

    # ICP match
    icp_match = score_company_against_icp(
        company_name=company_name,
        description=description,
        categories=categories,
        address=address,
        employee_count=hit.employee_count,
        decision_maker_title=hit.contact_title or "",
        config=config,
    )
    if not icp_match.matches:
        return {}

    # Company enrichment
    enrich = find_company.enrich_company(company_name=company_name, website=hit.website) if hit.website else {}
    if enrich.get("emails"):
        if not hit.contact_email:
            # pick the first non-generic one
            for e in enrich["emails"]:
                if not e.lower().startswith(("info@", "hello@", "contact@", "office@", "support@", "noreply@", "admin@")):
                    hit.contact_email = e
                    break
            if not hit.contact_email and enrich["emails"]:
                hit.contact_email = enrich["emails"][0]
    if enrich.get("description") and not hit.description:
        hit.description = enrich["description"]
    if enrich.get("employee_count_hint") and not hit.employee_count:
        hit.employee_count = enrich["employee_count_hint"]

    # Decision-maker
    target_titles = config.decision_maker_titles(icp_match.industry_key or industry["key"])
    dm = find_dm.find_decision_maker(
        company_name=company_name,
        website=hit.website,
        industry_key=icp_match.industry_key or industry["key"],
        target_titles=target_titles,
        known_emails=[e for e in ([hit.contact_email] + enrich.get("emails", [])) if e],
    )

    # Email: try Apollo/Hunter/Snov-returned first, then domain guess + verify
    email = dm.get("email") or hit.contact_email
    email_status = "missing"
    if email and "@" in email:
        # Try to verify (SMTP MX) — best effort, short timeout
        try:
            email_status = find_email.smtp_verify(email, timeout=4)
        except Exception:
            email_status = "unknown"
        if email_status in ("invalid", "unknown"):
            # try a guess
            domain = find_email.domain_from_website(hit.website)
            if domain and dm.get("name"):
                first, _, last = (dm["name"].partition(" "))
                guesses = find_email.guess_emails(first_name=first, last_name=last, domain=domain)
                for g in guesses:
                    s = find_email.smtp_verify(g, timeout=4)
                    if s in ("ok", "catch_all"):
                        email = g
                        email_status = s
                        break

    # Social intent (per industry)
    intent_signals = (social_signals or {}).get(icp_match.industry_key or industry["key"], [])

    # Feature map
    fm = map_features(icp_match.industry_key or industry["key"], config)

    lead = {
        "company_name": company_name,
        "domain": _domain_of(hit.website),
        "website": hit.website,
        "address": hit.address,
        "industry_key": icp_match.industry_key,
        "industry_label": industry.get("label"),
        "employee_count": hit.employee_count,
        "source": hit.source,
        "contact_name": dm.get("name") or hit.contact_name,
        "contact_title": dm.get("title") or hit.contact_title,
        "contact_email": email,
        "contact_phone": hit.phone,
        "contact_linkedin": hit.contact_linkedin or dm.get("linkedin"),
        "email_status": email_status,
        "decision_maker_title_match": icp_match.decision_maker_match,
        "intent_signals": intent_signals,
        "icp_reasons": icp_match.reasons,
        "recommended_agents": fm["recommended_agents"],
        "why_omni": " · ".join(fm["pain_points"][:3]) if fm.get("pain_points") else "",
        "opener": fm.get("opener", ""),
        "description": hit.description or "",
        "first_seen": datetime.now(timezone.utc).isoformat(),
        "last_seen": datetime.now(timezone.utc).isoformat(),
    }
    scored = score_lead(lead)
    lead["score"] = scored.total
    lead["priority"] = scored.priority
    lead["score_breakdown"] = scored.to_dict()
    return lead


def run(
    *,
    config_dir: Optional[Path] = None,
    output_dir: Optional[Path] = None,
    industries: Optional[List[str]] = None,
    dry_run: bool = False,
    state_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run the full daily pipeline. Returns a dict with summary + path to outputs."""
    config = load_config(config_dir=config_dir)
    output_dir = output_dir or Path(config.get("output.directory", "./outputs"))
    state_path = state_path or Path(config.get("output.sqlite_state", "./data/state.sqlite"))
    output_dir.mkdir(parents=True, exist_ok=True)
    reporter.init_state(state_path)

    target_industries = config.industries
    if industries:
        wanted = set(industries)
        target_industries = [i for i in target_industries if i.get("key") in wanted]
    if not target_industries:
        return {"count": 0, "industries": [], "leads": [], "outputs": {}, "dry_run": dry_run}

    sources = _all_sources(config)
    enabled_sources = [s for s in sources if s.is_enabled()]
    log.info("Enabled sources: %s", ", ".join(s.name for s in enabled_sources))

    per_source_limit = int(config.sources.get("limits", {}).get("per_source_limit", 25))
    per_industry_limit = int(config.sources.get("limits", {}).get("per_industry_limit", 8))
    regions = config.regions or [{"country": "United States", "priority": 1}]
    primary_region = regions[0].get("country", "United States")

    daily_lead_target = config.daily_lead_target
    leads: List[Dict[str, Any]] = []

    # 1) collect social signals first (so we can attach to leads)
    social_signals: Dict[str, List] = {}
    social_src = next((s for s in enabled_sources if s.name == "social"), None)
    if social_src:
        for ind in target_industries:
            try:
                hits = social_src.search(
                    industry_key=ind["key"],
                    industry_label=ind.get("label", ind["key"]),
                    region=primary_region,
                    per_query_limit=5,
                )
                for h in hits:
                    social_signals[ind["key"]] = h.extras.get("intent_signals", [])
            except Exception as e:  # noqa: BLE001
                log.warning("[social] %s failed: %s", ind["key"], e)

    # 2) per-industry search
    for ind in target_industries:
        if len(leads) >= daily_lead_target:
            break
        all_hits: List[SourceHit] = []
        for src in enabled_sources:
            if src.name == "social":
                continue
            hits = _search_one(src, ind, primary_region, per_source_limit)
            all_hits.extend(hits)
        all_hits = dedupe_by_domain(all_hits)[: per_industry_limit * 2]
        log.info("[%s] collected %d unique hits", ind["key"], len(all_hits))

        for hit in all_hits:
            if len(leads) >= daily_lead_target:
                break
            lead = _enrich_hit(hit, ind, config, social_signals)
            if not lead:
                continue
            domain = lead.get("domain")
            email = lead.get("contact_email")
            if reporter.is_seen(state_path, domain=domain, email=email):
                continue
            leads.append(lead)

    # 3) sort + rank
    leads.sort(key=lambda l: (l.get("score", 0), l.get("intent_signals") and 1 or 0), reverse=True)
    for i, l in enumerate(leads, start=1):
        l["rank"] = i

    # 4) write outputs
    out_paths: Dict[str, str] = {}
    today = datetime.now().strftime("%Y-%m-%d")
    formats = config.get("output.formats", ["csv", "json", "html"])
    if not dry_run:
        for fmt in formats:
            p = output_dir / f"leads_{today}.{fmt}"
            if fmt == "csv":
                reporter.write_csv(leads, p)
            elif fmt == "json":
                reporter.write_json(leads, p)
            elif fmt == "html":
                reporter.write_html(leads, p)
            out_paths[fmt] = str(p)
        for l in leads:
            reporter.mark_seen(state_path, l)

    return {
        "count": len(leads),
        "industries": [i["key"] for i in target_industries],
        "leads": leads,
        "outputs": out_paths,
        "dry_run": dry_run,
        "state_path": str(state_path),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
