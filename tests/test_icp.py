"""Tests for ICP matching."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from omni_lead.config import load_config  # noqa: E402
from omni_lead.icp import detect_industry_key, score_company_against_icp  # noqa: E402


def test_detect_industry_key():
    assert detect_industry_key("Bob's HVAC and Cooling")[0] == "hvac"
    assert detect_industry_key("Patel Family Dental")[0] == "dental"
    assert detect_industry_key("Smith & Co. CPAs - Tax & Accounting")[0] == "accounting"
    assert detect_industry_key("Some random unrelated thing")[0] is None
    print("✓ detect_industry_key")


def test_icp_match_hvac():
    cfg = load_config(config_dir=HERE / "config")
    m = score_company_against_icp(
        company_name="Apex HVAC",
        description="Heating and cooling repair",
        categories=["HVAC contractor"],
        address="123 Main St, Cincinnati, OH",
        employee_count=8,
        decision_maker_title="Owner",
        config=cfg,
    )
    assert m.industry_key == "hvac", m
    assert m.decision_maker_match is True
    assert m.matches is True
    print("✓ icp_match_hvac")


def test_icp_match_excluded():
    cfg = load_config(config_dir=HERE / "config")
    m = score_company_against_icp(
        company_name="ServiceTitan HQ",
        description="Enterprise software for HVAC",
        categories=["software"],
        address="Santa Barbara, CA",
        employee_count=2000,
        decision_maker_title="CEO",
        config=cfg,
    )
    assert m.matches is False
    assert any("excluded" in r for r in m.reasons)
    print("✓ icp_match_excluded")


if __name__ == "__main__":
    test_detect_industry_key()
    test_icp_match_hvac()
    test_icp_match_excluded()
    print("\nAll ICP tests passed.")
