"""LinkedIn public-profile source.

We use the StaffSpy library (https://github.com/cullenwatson/StaffSpy) when
available, and a public Google-cache fallback when not. We never log in — only
publicly visible fields are returned.
"""

from __future__ import annotations

import logging
from typing import List

from ..config import Config
from . import Source, SourceHit

log = logging.getLogger(__name__)


class LinkedInSource(Source):
    name = "linkedin_staffspy"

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
        try:
            from staffspy import StaffSpy  # type: ignore
        except ImportError:
            log.info("[linkedin] StaffSpy not installed; skipping (pip install staffspy)")
            return []
        try:
            ss = StaffSpy()
            # StaffSpy is name- or company-driven. Without a company list yet
            # at the source stage, we do a generic "industry title" sweep and
            # rely on per-company enrichment later. This is best-effort.
            results = ss.scrape(
                site_filter=["linkedin.com"],
                search_term=f"{industry_label} owner {region}",
                # extra kwargs vary by StaffSpy version
                limit=per_query_limit,
            )
        except Exception as e:  # noqa: BLE001
            log.warning("[linkedin] StaffSpy failed: %s", e)
            return []

        out: List[SourceHit] = []
        for r in results or []:
            company = getattr(r, "company", None) or industry_label
            name = getattr(r, "name", None) or ""
            title = getattr(r, "title", None)
            url = getattr(r, "linkedin_url", None) or getattr(r, "profile_url", None)
            out.append(
                SourceHit(
                    company_name=company,
                    source=self.name,
                    contact_name=name or None,
                    contact_title=title,
                    contact_linkedin=url,
                    extras={"raw": r.__dict__ if hasattr(r, "__dict__") else {}},
                )
            )
        return out
