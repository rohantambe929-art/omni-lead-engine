"""Decision-maker finder.

For a given (company_name, website, industry_key), identify the most likely
target person using a simple priority list + StaffSpy public lookup.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

import requests

log = logging.getLogger(__name__)


GENERIC_PREFIXES = ["info@", "hello@", "contact@", "office@", "support@", "noreply@", "admin@"]


def _looks_generic(email: str) -> bool:
    e = (email or "").lower()
    return any(e.startswith(p) for p in GENERIC_PREFIXES)


def _extract_name_from_email(email: str) -> tuple:
    e = (email or "").split("@")[0]
    e = re.sub(r"[._\-+]+", " ", e).strip()
    parts = e.split()
    if not parts:
        return ("", "")
    if len(parts) == 1:
        return (parts[0].title(), "")
    return (parts[0].title(), " ".join(parts[1:]).title())


def find_decision_maker(
    *,
    company_name: str,
    website: Optional[str],
    industry_key: str,
    target_titles: List[str],
    known_emails: List[str] = (),
) -> Dict[str, Any]:
    """Return a dict with name/title/email/linkedin for the most likely DM.

    Pure local logic — no network. Caller is expected to have already run
    Apollo/Hunter/Snov/StaffSpy and pass back what they found via
    ``known_emails``. The function then picks the best email that maps to a
    non-generic address and parses the name.
    """
    chosen: Dict[str, Any] = {
        "name": None,
        "title": (target_titles[0] if target_titles else "Owner"),
        "email": None,
        "linkedin": None,
    }
    # 1) prefer a non-generic email
    for em in known_emails or []:
        if em and not _looks_generic(em):
            chosen["email"] = em
            first, last = _extract_name_from_email(em)
            if first:
                chosen["name"] = f"{first} {last}".strip()
            break
    if not chosen["email"]:
        # 2) any email at all
        for em in known_emails or []:
            if em:
                chosen["email"] = em
                first, last = _extract_name_from_email(em)
                if first:
                    chosen["name"] = f"{first} {last}".strip()
                break
    if not chosen["email"]:
        # 3) construct a guess from company domain
        if website:
            from urllib.parse import urlparse
            host = urlparse(website if website.startswith("http") else "https://" + website).netloc.lower()
            if host.startswith("www."):
                host = host[4:]
            chosen["email"] = f"owner@{host}"
            chosen["name"] = "Owner"
    if not chosen["title"]:
        chosen["title"] = (target_titles[0] if target_titles else "Owner")
    return chosen
