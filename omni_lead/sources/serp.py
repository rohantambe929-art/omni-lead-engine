"""DuckDuckGo + Bing SERP source — no API keys.

Returns company-name / website candidates for a given industry + region.
"""

from __future__ import annotations

import logging
import re
from typing import List
from urllib.parse import urlparse

from ..config import Config
from . import Source, SourceHit

log = logging.getLogger(__name__)


class SerpSource(Source):
    name = "serp"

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
            import requests
        except ImportError:
            log.warning("[serp] `requests` not installed")
            return []

        engines = self.config.sources.get("sources", {}).get("serp", {}).get(
            "engines", ["duckduckgo", "bing"]
        )
        queries = [f"{industry_label} companies {region}", f'"{industry_label}" "{region}" owner']

        hits: List[SourceHit] = []
        for q in queries[:2]:
            if "duckduckgo" in engines:
                hits.extend(self._ddg(q, per_query_limit, requests))
            if "bing" in engines:
                hits.extend(self._bing(q, per_query_limit, requests))
        return hits

    def _extract_urls(self, html: str) -> List[tuple]:
        out = []
        for m in re.finditer(r'href="(https?://[^"]+)"', html):
            url = m.group(1)
            if "duckduckgo.com" in url or "bing.com" in url or "microsofttranslator" in url:
                continue
            host = urlparse(url).netloc.lower()
            if host.startswith("www."):
                host = host[4:]
            if not host or "." not in host:
                continue
            out.append((host, url))
        return out

    def _ddg(self, query: str, limit: int, requests) -> List[SourceHit]:
        try:
            r = requests.get(
                "https://html.duckduckgo.com/html/",
                params={"q": query},
                headers={"User-Agent": "Mozilla/5.0 (compatible; OmniLead/0.1)"},
                timeout=20,
            )
            r.raise_for_status()
        except Exception as e:  # noqa: BLE001
            log.warning("[serp] ddg failed for '%s': %s", query, e)
            return []
        seen = set()
        out: List[SourceHit] = []
        for host, url in self._extract_urls(r.text):
            if host in seen:
                continue
            seen.add(host)
            out.append(SourceHit(company_name=host.split(".")[0].title(), source=self.name, website=url, extras={"query": query}))
            if len(out) >= limit:
                break
        return out

    def _bing(self, query: str, limit: int, requests) -> List[SourceHit]:
        try:
            r = requests.get(
                "https://www.bing.com/search",
                params={"q": query, "count": str(limit)},
                headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"},
                timeout=20,
            )
            r.raise_for_status()
        except Exception as e:  # noqa: BLE001
            log.warning("[serp] bing failed for '%s': %s", query, e)
            return []
        seen = set()
        out: List[SourceHit] = []
        for host, url in self._extract_urls(r.text):
            if host in seen:
                continue
            seen.add(host)
            out.append(SourceHit(company_name=host.split(".")[0].title(), source=self.name, website=url, extras={"query": query}))
            if len(out) >= limit:
                break
        return out
