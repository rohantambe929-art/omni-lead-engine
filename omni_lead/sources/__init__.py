"""Source adapter interface.

Every external data source (Google Maps, Hunter, Snov, Apollo, theHarvester,
LinkedIn, Social) implements ``Source``. The pipeline calls ``search`` and
receives raw ``SourceHit`` records. Enrichment + scoring happens downstream.
"""

from __future__ import annotations

import abc
import logging
import os
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional

from ..config import Config

log = logging.getLogger(__name__)


@dataclass
class SourceHit:
    """One raw hit from a source, before enrichment + scoring."""

    company_name: str
    source: str
    website: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    categories: List[str] = field(default_factory=list)
    description: str = ""
    employee_count: Optional[int] = None
    rating: Optional[float] = None
    reviews_count: Optional[int] = None
    # Decision-maker fields, if the source already returned them
    contact_name: Optional[str] = None
    contact_title: Optional[str] = None
    contact_email: Optional[str] = None
    contact_linkedin: Optional[str] = None
    # Free-form extras
    extras: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "company_name": self.company_name,
            "source": self.source,
            "website": self.website,
            "phone": self.phone,
            "address": self.address,
            "categories": list(self.categories),
            "description": self.description,
            "employee_count": self.employee_count,
            "rating": self.rating,
            "reviews_count": self.reviews_count,
            "contact_name": self.contact_name,
            "contact_title": self.contact_title,
            "contact_email": self.contact_email,
            "contact_linkedin": self.contact_linkedin,
            "extras": dict(self.extras),
        }


class Source(abc.ABC):
    """Base class for all data sources."""

    name: str = "base"

    def __init__(self, config: Config) -> None:
        self.config = config

    def is_enabled(self) -> bool:
        """Return True if the source is enabled (always on unless explicitly disabled)."""
        section = self.config.sources.get("sources", {}).get(self.name, {})
        if isinstance(section, dict) and section.get("enabled") is False:
            return False
        if isinstance(section, dict) and "enabled_when_env" in section:
            return bool(os.environ.get(section["enabled_when_env"]))
        return True

    @abc.abstractmethod
    def search(
        self,
        *,
        industry_key: str,
        industry_label: str,
        region: str = "United States",
        per_query_limit: int = 20,
    ) -> List[SourceHit]:
        """Return raw hits for the given industry + region."""

    def safe(self, func, *args, **kwargs):
        """Run a callable, swallow exceptions, log a warning."""
        try:
            return func(*args, **kwargs)
        except Exception as e:  # noqa: BLE001
            log.warning("[%s] %s failed: %s", self.name, func.__name__, e)
            return None


def dedupe_by_domain(hits: Iterable[SourceHit]) -> List[SourceHit]:
    """Drop hits that look like the same company (by website domain or name)."""
    seen_domains = set()
    seen_names = set()
    out: List[SourceHit] = []
    for h in hits:
        domain = None
        if h.website:
            from urllib.parse import urlparse
            try:
                domain = urlparse(h.website if h.website.startswith("http") else "http://" + h.website).netloc.lower()
                if domain.startswith("www."):
                    domain = domain[4:]
            except Exception:
                domain = None
        name_key = (h.company_name or "").lower().strip()
        if domain and domain in seen_domains:
            continue
        if name_key and name_key in seen_names:
            continue
        if domain:
            seen_domains.add(domain)
        if name_key:
            seen_names.add(name_key)
        out.append(h)
    return out
