"""Lead scoring — 0..100 across five dimensions + source bonus.

Mirrors the rubric from the ``b2b-lead-generation`` skill:

| Dimension               | Weight |
|-------------------------|--------|
| Demand clarity          | 30 %   |
| Company size            | 20 %   |
| Decision-maker access   | 20 %   |
| Timing urgency          | 15 %   |
| Match degree            | 15 %   |
+ source-weighted bonus
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)


@dataclass
class Score:
    total: int
    priority: str            # "high" | "medium" | "low"
    breakdown: Dict[str, int]
    source_bonus: int
    notes: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total": self.total,
            "priority": self.priority,
            "breakdown": self.breakdown,
            "source_bonus": self.source_bonus,
            "notes": self.notes,
        }


def _clamp(n: int, lo: int = 0, hi: int = 100) -> int:
    return max(lo, min(hi, n))


def _score_company_size(emp_estimate: Optional[int], sweet_min: int = 1, sweet_max: int = 50) -> int:
    if emp_estimate is None:
        return 60  # unknown → middle
    if sweet_min <= emp_estimate <= sweet_max:
        if emp_estimate <= 20:
            return 95
        return 80
    if emp_estimate < sweet_min:
        return 40
    return 50


def _score_dm_accessibility(email_status: str, has_phone: bool, has_linkedin: bool) -> int:
    s = 0
    if email_status == "ok":
        s += 70
    elif email_status == "catch_all":
        s += 55
    elif email_status == "unknown":
        s += 40
    elif email_status == "invalid":
        s += 10
    if has_phone:
        s += 15
    if has_linkedin:
        s += 10
    return _clamp(s)


def _score_timing(intent_signals: List[Dict], last_activity: Optional[str] = None) -> int:
    if intent_signals:
        # Fresh signals = high urgency
        top = max(intent_signals, key=lambda s: s.get("intent_score", 0))
        score = int(70 + 30 * float(top.get("intent_score", 0.5)))
        return _clamp(score)
    if last_activity:
        return 50
    return 35


def _score_match(has_email: bool, has_phone: bool, industry_match: bool, dm_match: bool) -> int:
    s = 0
    if industry_match:
        s += 35
    if dm_match:
        s += 25
    if has_email:
        s += 25
    if has_phone:
        s += 15
    return _clamp(s)


def _source_bonus(source: str) -> int:
    return {
        "apollo": 10,
        "hunter": 8,
        "snov": 8,
        "google_maps": 5,
        "serp": 4,
        "harvester": 6,
        "linkedin_staffspy": 6,
        "social": 8,
    }.get(source, 0)


def score_lead(lead: Dict[str, Any]) -> Score:
    """Score a single lead dict.

    Required fields in ``lead``:
      - source (str)
      - industry_key (str)
      - decision_maker_title_match (bool)
      - email_status (str) one of ok|catch_all|invalid|unknown|missing
      - intent_signals (list) optional
      - employee_count (int) optional
      - has_phone (bool) optional
      - has_linkedin (bool) optional
    """
    notes: List[str] = []
    source = lead.get("source", "")
    industry_match = bool(lead.get("industry_key"))
    dm_match = bool(lead.get("decision_maker_title_match"))
    has_email = bool(lead.get("contact_email"))
    has_phone = bool(lead.get("contact_phone"))
    has_linkedin = bool(lead.get("contact_linkedin"))
    email_status = lead.get("email_status", "ok" if has_email else "missing")
    intent_signals = lead.get("intent_signals", []) or []
    emp = lead.get("employee_count")

    demand = 50
    if intent_signals:
        demand = min(100, 60 + int(intent_signals[0].get("intent_score", 0.5) * 40))
        notes.append(f"intent_signals={len(intent_signals)}")

    size = _score_company_size(emp)
    dm_acc = _score_dm_accessibility(email_status, has_phone, has_linkedin)
    timing = _score_timing(intent_signals)
    match = _score_match(has_email, has_phone, industry_match, dm_match)

    raw = (
        demand * 0.30
        + size * 0.20
        + dm_acc * 0.20
        + timing * 0.15
        + match * 0.15
    )
    bonus = _source_bonus(source)
    total = _clamp(int(raw + bonus))
    priority = "high" if total >= 80 else "medium" if total >= 50 else "low"
    return Score(
        total=total,
        priority=priority,
        breakdown={
            "demand_clarity": int(demand),
            "company_size": int(size),
            "dm_accessibility": int(dm_acc),
            "timing_urgency": int(timing),
            "match_degree": int(match),
        },
        source_bonus=bonus,
        notes=notes,
    )
