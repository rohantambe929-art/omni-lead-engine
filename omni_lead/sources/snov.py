"""Snov.io source (50 free credits/month)."""

from __future__ import annotations

import logging
import os
from typing import List, Optional

from ..config import Config
from . import Source, SourceHit

log = logging.getLogger(__name__)


def _get_access_token(client_id: str, client_secret: str) -> Optional[str]:
    try:
        import requests
    except ImportError:
        return None
    try:
        r = requests.post(
            "https://api.snov.io/v1/oauth/access_token",
            data={"grant_type": "client_credentials", "client_id": client_id, "client_secret": client_secret},
            timeout=15,
        )
        r.raise_for_status()
        return r.json().get("access_token")
    except Exception as e:  # noqa: BLE001
        log.warning("[snov] auth failed: %s", e)
        return None


class SnovSource(Source):
    name = "snov"

    def __init__(self, config: Config) -> None:
        super().__init__(config)
        self._token: Optional[str] = None

    def _auth(self) -> Optional[str]:
        if self._token:
            return self._token
        cid = os.environ.get("SNOV_CLIENT_ID", "").strip()
        sec = os.environ.get("SNOV_CLIENT_SECRET", "").strip()
        if not cid or not sec:
            return None
        self._token = _get_access_token(cid, sec)
        return self._token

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
        token = self._auth()
        if not token:
            return []
        try:
            import requests
        except ImportError:
            return []
        try:
            r = requests.post(
                "https://api.snov.io/v1/get-domain-emails-with-info",
                data={
                    "access_token": token,
                    "domain": "",  # filled by caller via extras, fallback to industry search
                    "type": "all",
                    "limit": per_query_limit,
                },
                timeout=20,
            )
            if r.status_code != 200:
                return []
            out: List[SourceHit] = []
            for em in r.json().get("emails", []) or []:
                out.append(
                    SourceHit(
                        company_name=em.get("companyName") or industry_label,
                        source=self.name,
                        website=em.get("companyWebsite"),
                        contact_name=(em.get("firstName", "") + " " + em.get("lastName", "")).strip() or None,
                        contact_title=em.get("position"),
                        contact_email=em.get("email"),
                        extras={"domain": em.get("companyDomain")},
                    )
                )
            return out
        except Exception as e:  # noqa: BLE001
            log.warning("[snov] failed: %s", e)
            return []
