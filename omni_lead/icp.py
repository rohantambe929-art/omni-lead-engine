"""ICP (Ideal Customer Profile) matching.

Pure functions — no network. Given a candidate company + decision-maker,
return whether it matches the configured ICP, and which industry key it's
likely in.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

from .config import Config


# Canonical industry keys to lowercase match tokens
INDUSTRY_KEYWORDS: Dict[str, List[str]] = {
    "hvac": ["hvac", "heating", "cooling", "air condition", "ac repair", "furnace", "heat pump"],
    "plumbing": ["plumb", "drain clean", "water heater", "sewer", "pipe"],
    "electrical": ["electric", "electrical", "wiring", "rewire"],
    "appliance_repair": ["appliance", "washer", "dryer", "dishwasher", "refrigerator"],
    "auto_repair": ["auto repair", "mechanic", "auto body", "transmission", "brake"],
    "dental": ["dental", "dentist", "orthodontic", "teeth", "oral"],
    "chiropractic": ["chiro", "chiropract", "spinal"],
    "med_spa": ["med spa", "medical spa", "aesthetic", "botox", "filler"],
    "accounting": ["cpa", "accounting", "accountant", "tax prepar", "tax service", "audit"],
    "bookkeepers": ["bookkeep", "bookkeeping"],
    "payroll": ["payroll", "hr services"],
    "criminal_defense_law": ["criminal defense", "criminal law", "dui", "defense attorney", "defence"],
    "family_law": ["family law", "divorce", "custody"],
    "estate_planning_law": ["estate planning", "wills and trusts", "probate", "elder law"],
    "immigration_law": ["immigration", "visa", "asylum", "daca"],
    "daycare": ["daycare", "childcare", "child care", "preschool", "day care"],
    "gym": ["gym", "fitness", "crossfit", "yoga studio", "martial arts"],
    "junk_removal": ["junk removal", "hauling", "junk hauling"],
    "roofing": ["roofing", "roofer", "roof repair", "gutter"],
    "mortgage_brokers": ["mortgage", "loan officer"],
    "staffing": ["staffing", "temp agency", "recruiting agency", "placement"],
    "msp": ["managed it", "msp", "it services", "it support"],
}


@dataclass
class ICPMatch:
    """Result of matching a candidate against the ICP."""

    matches: bool
    industry_key: Optional[str]
    matched_keywords: List[str]
    employee_size_estimate: Optional[int]
    region_match: Optional[str]
    decision_maker_match: bool
    score: float            # 0..1
    reasons: List[str]


def detect_industry_key(text: str) -> Tuple[Optional[str], List[str]]:
    """Return the most likely industry key for the given text + matched keywords."""
    if not text:
        return None, []
    text_l = text.lower()
    scored: List[Tuple[str, List[str]]] = []
    for key, keywords in INDUSTRY_KEYWORDS.items():
        hits = [k for k in keywords if k in text_l]
        if hits:
            scored.append((key, hits))
    if not scored:
        return None, []
    # Best = most keyword matches, then longer keywords (more specific)
    scored.sort(key=lambda x: (len(x[1]), sum(len(k) for k in x[1])), reverse=True)
    return scored[0][0], scored[0][1]


def _parse_employee_count(raw: Optional[str]) -> Optional[int]:
    if not raw:
        return None
    if isinstance(raw, int):
        return raw
    s = str(raw).lower()
    m = re.search(r"(\d+)\s*[-–]\s*(\d+)", s)
    if m:
        return (int(m.group(1)) + int(m.group(2))) // 2
    m = re.search(r"(\d+)\s*\+?", s)
    if m:
        return int(m.group(1))
    return None


def _region_match(text: str, regions: List[Dict]) -> Optional[str]:
    if not text:
        return None
    t = text.lower()
    for r in regions:
        c = r.get("country", "").lower()
        if not c:
            continue
        if c in t:
            return c.title()
        # US state code heuristic
        if c == "united states":
            us_states = {
                "al", "ak", "az", "ar", "ca", "co", "ct", "de", "fl", "ga", "hi", "id",
                "il", "in", "ia", "ks", "ky", "la", "me", "md", "ma", "mi", "mn", "ms",
                "mo", "mt", "ne", "nv", "nh", "nj", "nm", "ny", "nc", "nd", "oh", "ok",
                "or", "pa", "ri", "sc", "sd", "tn", "tx", "ut", "vt", "va", "wa", "wv",
                "wi", "wy", "dc",
            }
            tokens = re.findall(r"\b[a-z]{2}\b", t)
            if any(tok in us_states for tok in tokens):
                return "United States"
    return None


def _decision_maker_match(title: str, titles: List[str]) -> bool:
    if not title or not titles:
        return False
    t = title.lower()
    for needle in titles:
        if needle and needle.lower() in t:
            return True
    return False


def _exclusion_check(
    text: str,
    company_name: str,
    exclusions: Dict,
) -> Optional[str]:
    if not text:
        return None
    t = text.lower()
    for brand in exclusions.get("competitor_brands", []):
        if brand and brand.lower() in t:
            return f"competitor_brand:{brand}"
    for kw in exclusions.get("too_big_keywords", []):
        if kw and kw.lower() in t:
            return f"too_big:{kw}"
    return None


def score_company_against_icp(
    *,
    company_name: str,
    description: str = "",
    categories: Iterable[str] = (),
    address: str = "",
    employee_count: Optional[int] = None,
    decision_maker_title: str = "",
    config: Config,
) -> ICPMatch:
    """Score a candidate against the configured ICP. Returns an ICPMatch."""
    industries = config.industries
    if not industries:
        return ICPMatch(
            matches=False, industry_key=None, matched_keywords=[],
            employee_size_estimate=None, region_match=None,
            decision_maker_match=False, score=0.0,
            reasons=["no_industries_configured"],
        )

    haystack = " ".join(
        [company_name or "", description or "", " ".join(categories or []), address or ""]
    )

    # 1) detect industry
    industry_key, matched_keywords = detect_industry_key(haystack)
    if not industry_key:
        return ICPMatch(
            matches=False, industry_key=None, matched_keywords=[],
            employee_size_estimate=_parse_employee_count(str(employee_count) if employee_count else None),
            region_match=_region_match(haystack, config.regions),
            decision_maker_match=False, score=0.1,
            reasons=["industry_not_detected"],
        )

    valid_industry_keys = {i["key"] for i in industries if "key" in i}
    if industry_key not in valid_industry_keys:
        return ICPMatch(
            matches=False, industry_key=industry_key, matched_keywords=matched_keywords,
            employee_size_estimate=_parse_employee_count(str(employee_count) if employee_count else None),
            region_match=_region_match(haystack, config.regions),
            decision_maker_match=False, score=0.2,
            reasons=[f"industry_detected_but_not_in_icp:{industry_key}"],
        )

    # 2) region
    region_match = _region_match(haystack, config.regions)

    # 3) employee size
    size_min = config.icp.get("icp", {}).get("company_size", {}).get("min_employees", 1)
    size_max = config.icp.get("icp", {}).get("company_size", {}).get("max_employees", 50)
    parsed_size = _parse_employee_count(str(employee_count) if employee_count else None)
    in_size = True
    if parsed_size is not None:
        in_size = size_min <= parsed_size <= size_max

    # 4) decision-maker title
    titles = config.decision_maker_titles(industry_key)
    dm_match = _decision_maker_match(decision_maker_title, titles)

    # 5) exclusion check
    excluded = _exclusion_check(haystack, company_name, config.exclusions)

    # 6) compose reasons and score
    reasons: List[str] = []
    score = 0.0

    if industry_key in valid_industry_keys:
        score += 0.4
        reasons.append(f"industry_match:{industry_key}")

    if region_match:
        score += 0.15
        reasons.append(f"region_match:{region_match}")
    else:
        reasons.append("region_not_confirmed")

    if parsed_size is None:
        score += 0.1
        reasons.append("size_unknown_assumed_ok")
    elif in_size:
        score += 0.2
        reasons.append(f"size_in_range:{parsed_size}")
    else:
        reasons.append(f"size_out_of_range:{parsed_size}")
        score += 0.0

    if dm_match:
        score += 0.15
        reasons.append(f"decision_maker_title_match:{decision_maker_title}")

    if excluded:
        reasons.append(f"excluded:{excluded}")
        score = min(score, 0.05)

    matches = (
        industry_key in valid_industry_keys
        and not excluded
        and (region_match is not None or True)  # region optional
        and (parsed_size is None or in_size)
    )

    return ICPMatch(
        matches=matches,
        industry_key=industry_key,
        matched_keywords=matched_keywords,
        employee_size_estimate=parsed_size,
        region_match=region_match,
        decision_maker_match=dm_match,
        score=min(1.0, score),
        reasons=reasons,
    )
