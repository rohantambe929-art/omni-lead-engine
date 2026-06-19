"""Product-feature → industry mapping.

For each lead, pick the matching vertical's pain-points, recommended agents,
and a tailored opener. Used by the reporter to fill the
``why_omni_for_them`` field.
"""

from __future__ import annotations

from typing import Any, Dict


def map_features(industry_key: str, config) -> Dict[str, Any]:
    """Return a feature map for a given industry key. Falls back to default."""
    product = config.product or {}
    block = product.get(industry_key) or product.get("default") or {}
    return {
        "industry_key": industry_key,
        "pain_points": block.get("pain_points", []),
        "recommended_agents": block.get("recommended_agents", []),
        "primary_stat": block.get("primary_stat", ""),
        "social_proof": block.get("social_proof", ""),
        "opener": (block.get("opener") or product.get("default", {}).get("opener", "")).strip(),
    }
