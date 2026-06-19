"""Email finder + verifier.

Two layers:

1. *Pattern guess* — common corporate formats (first.last, f.last, firstl).
2. *SMTP MX verify* — connect to the mail server, ask if the address exists
   (RCPT TO). Many servers will lie (catch-all), so we treat 'unverifiable'
   as a soft pass.

The free-tier email APIs (Hunter, Snov, Apollo) run earlier in the pipeline;
this module is the offline fallback.
"""

from __future__ import annotations

import logging
import re
import smtplib
import socket
from typing import Iterable, List, Optional
from urllib.parse import urlparse

log = logging.getLogger(__name__)

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def _valid(email: str) -> bool:
    return bool(email and EMAIL_RE.match(email))


def guess_emails(
    *,
    first_name: str,
    last_name: str,
    domain: str,
    patterns: Iterable[str] = ("first.last", "f.last", "firstl", "first", "last"),
) -> List[str]:
    """Generate candidate emails from name + domain using common patterns."""
    if not domain or not first_name:
        return []
    domain = domain.lower().strip()
    f = first_name.lower().replace(" ", "")
    l = last_name.lower().replace(" ", "") if last_name else ""
    out: List[str] = []
    for pat in patterns:
        if pat == "first.last" and f and l:
            out.append(f"{f}.{l}@{domain}")
        elif pat == "f.last" and f and l:
            out.append(f"{f[0]}.{l}@{domain}")
        elif pat == "firstl" and f and l:
            out.append(f"{f}{l[0]}@{domain}")
        elif pat == "first" and f:
            out.append(f"{f}@{domain}")
        elif pat == "last" and l:
            out.append(f"{l}@{domain}")
    seen = set()
    deduped = []
    for e in out:
        if _valid(e) and e not in seen:
            seen.add(e)
            deduped.append(e)
    return deduped


def domain_from_website(website: Optional[str]) -> Optional[str]:
    if not website:
        return None
    try:
        host = urlparse(website if website.startswith("http") else "https://" + website).netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        return host or None
    except Exception:
        return None


def smtp_verify(email: str, timeout: int = 8) -> str:
    """Return one of: 'ok' | 'catch_all' | 'invalid' | 'unknown'.

    Never raises. Does NOT send the email — only RCPT probes.
    """
    if not _valid(email):
        return "invalid"
    domain = email.split("@", 1)[1]
    try:
        # Resolve MX
        import dns.resolver  # type: ignore
        answers = dns.resolver.resolve(domain, "MX")
        mx = sorted(answers, key=lambda r: r.preference)[0].exchange.to_text()
    except Exception:
        # No dnspython — fall back to A record
        try:
            ip = socket.gethostbyname(domain)
            mx = domain
        except Exception:
            return "unknown"
    try:
        with smtplib.SMTP(timeout=timeout) as s:
            s.connect(mx)
            s.helo("omni-lead-engine.local")
            s.mail("verify@omni-lead-engine.local")
            code, _ = s.rcpt(email)
            if code in (250, 251):
                return "ok"
            if code in (550, 551, 553):
                return "invalid"
            return "unknown"
    except smtplib.SMTPServerDisconnected:
        return "unknown"
    except (socket.timeout, OSError):
        return "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"
