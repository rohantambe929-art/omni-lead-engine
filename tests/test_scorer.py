"""Tests for lead scoring."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from omni_lead.scorer import score_lead  # noqa: E402


def test_score_high():
    lead = {
        "source": "apollo",
        "industry_key": "hvac",
        "decision_maker_title_match": True,
        "contact_email": "owner@apex.com",
        "contact_phone": "+1-555-0100",
        "contact_linkedin": "https://linkedin.com/in/test",
        "email_status": "ok",
        "employee_count": 8,
        "intent_signals": [{"intent_score": 0.9, "url": "x", "text": "y", "matched_keywords": ["missed calls"]}],
    }
    s = score_lead(lead)
    assert s.total >= 80, s
    assert s.priority == "high"
    print("✓ score_high")


def test_score_low():
    lead = {
        "source": "serp",
        "industry_key": "hvac",
        "decision_maker_title_match": False,
        "contact_email": None,
        "contact_phone": None,
        "email_status": "missing",
        "employee_count": None,
        "intent_signals": [],
    }
    s = score_lead(lead)
    assert s.total < 60
    assert s.priority in ("low", "medium")
    print("✓ score_low")


if __name__ == "__main__":
    test_score_high()
    test_score_low()
    print("\nAll scorer tests passed.")
