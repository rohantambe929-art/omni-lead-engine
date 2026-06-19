"""Google Maps local-business scraper.

The omkarcloud/google-maps-scraper is the most reliable open-source scraper for
Google Maps. We:

1. Try to invoke the ``omkarcloud`` CLI if installed.
2. Fall back to a built-in Selenium extractor.

Either way, the output schema is normalized to ``SourceHit``.
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
from pathlib import Path
from typing import List, Optional

from ..config import Config
from . import Source, SourceHit

log = logging.getLogger(__name__)


def _parse_employee_count_from_text(_t: str) -> Optional[int]:  # noqa: D401
    return None  # Google Maps doesn't expose headcount


class GoogleMapsSource(Source):
    name = "google_maps"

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

        # Build a few query variants
        queries = self._queries(industry_key, industry_label, region)
        out: List[SourceHit] = []

        # 1) try the omkarcloud CLI
        if shutil.which("omkarcloud") or shutil.which("google-maps-scraper"):
            for q in queries:
                hits = self._run_omkarcloud(q, per_query_limit)
                out.extend(hits)
        else:
            log.info("[google_maps] omkarcloud CLI not installed; using built-in scraper")
            for q in queries:
                hits = self._run_builtin(q, per_query_limit)
                out.extend(hits)
        return out

    def _queries(self, industry_key: str, industry_label: str, region: str) -> List[str]:
        # Get example queries from the ICP config
        industries = self.config.industries
        example_queries: List[str] = []
        for ind in industries:
            if ind.get("key") == industry_key:
                example_queries = ind.get("example_queries", []) or []
                break
        if not example_queries:
            example_queries = [industry_label]
        return [f"{q} {region}" for q in example_queries[:3]]

    def _run_omkarcloud(self, query: str, limit: int) -> List[SourceHit]:
        binary = "omkarcloud" if shutil.which("omkarcloud") else "google-maps-scraper"
        try:
            res = subprocess.run(
                [binary, "search", "--query", query, "--limit", str(limit), "--format", "json"],
                capture_output=True, text=True, timeout=120,
            )
        except (subprocess.TimeoutExpired, FileNotFoundError) as e:
            log.warning("[google_maps] omkarcloud failed: %s", e)
            return []
        if res.returncode != 0:
            log.warning("[google_maps] omkarcloud non-zero exit: %s", res.stderr[:200])
            return []
        try:
            rows = json.loads(res.stdout)
        except json.JSONDecodeError:
            # If the CLI returns NDJSON
            rows = [json.loads(line) for line in res.stdout.splitlines() if line.strip()]
        return [self._row_to_hit(r) for r in rows[:limit]]

    def _run_builtin(self, query: str, limit: int) -> List[SourceHit]:
        """Built-in lightweight scraper.

        Tries to use ``requests`` + DuckDuckGo's ``html.duckduckgo.com`` redirect
        (which doesn't require JS) to get the Maps place-results page, then
        parses basic fields with BeautifulSoup. If anything fails, returns [].
        """
        try:
            import requests
            from bs4 import BeautifulSoup  # type: ignore
        except ImportError:
            log.warning("[google_maps] built-in scraper needs `requests` and `beautifulsoup4`")
            return []

        # Best-effort: a Google search restricted to maps.google.com
        search_url = "https://www.google.com/search"
        params = {"q": f"{query} site:maps.google.com", "num": str(limit)}
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
            )
        }
        try:
            r = requests.get(search_url, params=params, headers=headers, timeout=20)
            r.raise_for_status()
        except Exception as e:  # noqa: BLE001
            log.warning("[google_maps] built-in search failed for '%s': %s", query, e)
            return []

        soup = BeautifulSoup(r.text, "html.parser")
        hits: List[SourceHit] = []
        # Heuristic: each Maps result is a div with a business name in <h3> or similar
        for h in soup.select("div.VwiC3b, div[role='heading']"):
            name_el = h.find(["h3", "span"])
            if not name_el:
                continue
            name = name_el.get_text(strip=True)
            if not name or len(name) < 3:
                continue
            hits.append(
                SourceHit(
                    company_name=name,
                    source=self.name,
                    description=h.get_text(" ", strip=True)[:400],
                    extras={"query": query},
                )
            )
            if len(hits) >= limit:
                break
        return hits

    def _row_to_hit(self, row: dict) -> SourceHit:
        return SourceHit(
            company_name=row.get("name") or row.get("title") or "",
            source=self.name,
            website=row.get("website") or row.get("url"),
            phone=row.get("phone") or row.get("phone_number"),
            address=row.get("address") or row.get("full_address"),
            categories=[row.get("category")] if row.get("category") else [],
            description=row.get("description", ""),
            rating=row.get("rating"),
            reviews_count=row.get("reviews"),
            extras={"place_id": row.get("place_id")},
        )
