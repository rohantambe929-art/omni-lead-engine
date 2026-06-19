"""Hunter.io source (25 free searches/month).

https://hunter.io/api-documentation
"""

from __future__ import annotations

import logging
import os
from typing import List

from ..config import Config
from . import Source, SourceHit

log = logging.getLogger(__name__)


class HunterSource(Source):
    name = "hunter"

    def search(
        self,
        *,
        industry_key: str,
        industry_label: str,
        region: str = "United States",
        per_query_limit: int = 20,
    ) -> List[SourceHit]:
        api_key = os.environ.get("HUNTER_API_KEY", "").strip()
        if not api_key:
            return []
        try:
            import requests
        except ImportError:
            return []
        try:
            r = requests.get(
                "https://api.hunter.io/v2/domain-search",
                params={"company": industry_label, "country": region, "limit": per_query_limit, "api_key": api_key},
                timeout=20,
            )
            if r.status_code != 200:
                log.warning("[hunter] %s: %s", r.status_code, r.text[:200])
                return []
            data = r.json().get("data", {})
            domain = data.get("domain")
            emails = data.get("emails", []) or []
            company_name = data.get("organization") or domain or industry_label
            out: List[SourceHit] = []
            for em in emails:
                value = em.get("value", "")
                first, last = em.get("first_name", ""), em.get("last_name", "")
                out.append(
                    SourceHit(
                        company_name=company_name,
                        source=self.name,
                        website=f"https://{domain}" if domain else None,
                        contact_name=(f"{first} {last}").strip() or None,
                        contact_title=em.get("position"),
                        contact_email=value,
                        extras={"confidence": em.get("confidence"), "domain": domain},
                    )
                )
            return out
        except Exception as e:  # noqa: BLE001
            log.warning("[hunter] failed: %s", e)
            return []
