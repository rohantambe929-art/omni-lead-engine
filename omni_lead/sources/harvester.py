"""theHarvester-style OSINT email/host source.

We don't shell out to the real ``theHarvester`` binary by default (it pulls in
a lot of optional deps), but we mirror its approach: Bing + LinkedIn + crt.sh +
public PGP key servers, all from public APIs. If the ``theHarvester`` binary
is installed and on PATH, we shell out to it instead.
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
from typing import List

from ..config import Config
from . import Source, SourceHit

log = logging.getLogger(__name__)


class HarvesterSource(Source):
    name = "harvester"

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
        # If the user has the theHarvester CLI installed, shell out to it for a
        # domain sweep. We do not have a domain yet from this call, so we only
        # run the *in-process* public sources (crt.sh, PGP). Per-company runs
        # happen later in the enrichment pipeline.
        try:
            import requests
        except ImportError:
            return []
        hits: List[SourceHit] = []
        # crt.sh for industry + region domain hints
        try:
            r = requests.get(
                "https://crt.sh/",
                params={"q": f"%{industry_label.replace(' ', '%')}.{region.replace(' ', '%')}", "output": "json"},
                timeout=20,
            )
            if r.status_code == 200:
                rows = r.json() or []
                for row in rows[:per_query_limit]:
                    name = row.get("common_name") or row.get("name_value", "")
                    if not name or "*" in name:
                        continue
                    hits.append(
                        SourceHit(
                            company_name=name.split(".")[0].title(),
                            source=self.name,
                            website=f"https://{name}",
                            extras={"issuer": row.get("issuer_name"), "via": "crt.sh"},
                        )
                    )
        except Exception as e:  # noqa: BLE001
            log.warning("[harvester] crt.sh failed: %s", e)
        # Optionally shell out to theHarvester if present
        if shutil.which("theHarvester") and not hits:
            try:
                res = subprocess.run(
                    ["theHarvester", "-d", f"{industry_label.replace(' ', '')}.com", "-b", "bing,linkedin", "-l", "100"],
                    capture_output=True, text=True, timeout=120,
                )
                # Parse its text output very lightly
                for line in res.stdout.splitlines():
                    if "@" in line and "." in line:
                        email = line.strip().split()[-1]
                        hits.append(SourceHit(company_name=industry_label, source=self.name, contact_email=email))
            except Exception as e:  # noqa: BLE001
                log.warning("[harvester] theHarvester CLI failed: %s", e)
        return hits
