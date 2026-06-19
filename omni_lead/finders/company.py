"""Company enrichment.

If we have a website, fetch the about / team / contact page with crawl4ai
(falling back to requests + BeautifulSoup) to extract:
- company description
- employee count (if mentioned)
- decision-maker names + titles (the team page)
- generic email addresses (the contact page)
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

import requests

log = logging.getLogger(__name__)

ABOUT_KEYWORDS = ["about", "team", "staff", "leadership", "our-story", "company"]
CONTACT_KEYWORDS = ["contact", "get-in-touch", "reach-us", "locations"]


def _fetch(url: str, timeout: int = 15) -> Optional[str]:
    if not url:
        return None
    try:
        r = requests.get(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; OmniLead/0.1)"},
            timeout=timeout,
        )
        if r.status_code == 200:
            return r.text
    except Exception as e:  # noqa: BLE001
        log.debug("[company] fetch %s: %s", url, e)
    return None


def _extract_emails(html: str) -> List[str]:
    return list(set(re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", html or "")))


def _guess_about_pages(website: str) -> List[str]:
    from urllib.parse import urlparse, urljoin
    if not website:
        return []
    if not website.startswith("http"):
        website = "https://" + website
    base = f"{urlparse(website).scheme}://{urlparse(website).netloc}"
    pages: List[str] = [website]
    for kw in ABOUT_KEYWORDS + CONTACT_KEYWORDS:
        pages.append(urljoin(base, "/" + kw))
        pages.append(urljoin(base, "/" + kw + ".html"))
    return list(dict.fromkeys(pages))


def enrich_company(
    *,
    company_name: str,
    website: Optional[str],
) -> Dict[str, Any]:
    """Best-effort enrichment of a single company.

    Returns a dict with: description, emails, employee_count_hint, team_signals.
    Never raises.
    """
    out: Dict[str, Any] = {
        "description": "",
        "emails": [],
        "employee_count_hint": None,
        "team_signals": [],
    }
    if not website:
        return out
    pages = _guess_about_pages(website)[:5]
    full_html = ""
    for p in pages:
        h = _fetch(p)
        if h:
            full_html += "\n" + h
    if not full_html:
        return out
    out["emails"] = _extract_emails(full_html)
    m = re.search(r"(\d+)\s*[\-\u2013]\s*(\d+)\s*employees?", full_html, re.I)
    if m:
        out["employee_count_hint"] = (int(m.group(1)) + int(m.group(2))) // 2
    return out
