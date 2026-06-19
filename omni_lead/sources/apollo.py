"""Apollo.io source (limited free tier).

Uses the people-search endpoint to enrich a known company+title with a real
decision-maker email. Good for filling gaps left by Hunter/Snov.
"""

from __future__ import annotations

import logging
import os
from typing import List

from ..config import Config
from . import Source, SourceHit

log = logging.getLogger(__name__)


class ApolloSource(Source):
    name = "apollo"

    def search(
        self,
        *,
        industry_key: str,
        industry_label: str,
        region: str = "United States",
        per_query_limit: int = 20,
    ) -> List[SourceHit]:
        if not self.is_enabled():
            return []
        api_key = os.environ.get("APOLLO_API_KEY", "").strip()
        if not api_key:
            return []
        try:
            import requests
        except ImportError:
            return []
        try:
            r = requests.post(
                "https://api.apollo.io/v1/mixed_people/search",
                headers={"Cache-Control": "no-cache", "Content-Type": "application/json"},
                json={
                    "api_key": api_key,
                    "q_organization_keyword_tags": [industry_label],
                    "person_locations": [region],
                    "person_titles": [
                        "Owner", "Founder", "CEO", "President", "General Manager",
                        "Operations Manager", "Office Manager", "Managing Partner",
                        "Practice Manager", "Principal",
                    ],
                    "per_page": per_query_limit,
                },
                timeout=30,
            )
            if r.status_code != 200:
                log.warning("[apollo] %s: %s", r.status_code, r.text[:200])
                return []
            people = r.json().get("people", []) or []
            out: List[SourceHit] = []
            for p in people:
                org = p.get("organization") or {}
                out.append(
                    SourceHit(
                        company_name=org.get("name") or industry_label,
                        source=self.name,
                        website=org.get("website_url"),
                        contact_name=(p.get("first_name", "") + " " + p.get("last_name", "")).strip() or None,
                        contact_title=p.get("title"),
                        contact_email=p.get("email"),
                        contact_linkedin=p.get("linkedin_url"),
                        address=", ".join(filter(None, [org.get("city"), org.get("state"), org.get("country")])) or None,
                        employee_count=org.get("estimated_num_employees"),
                        description=org.get("short_description", ""),
                        extras={"apollo_id": p.get("id")},
                    )
                )
            return out
        except Exception as e:  # noqa: BLE001
            log.warning("[apollo] failed: %s", e)
            return []
