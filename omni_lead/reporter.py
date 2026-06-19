"""Reporter — writes daily outputs in CSV / JSON / HTML.

Also handles SQLite-backed state for dedupe + "actioned" tracking.
"""

from __future__ import annotations

import csv
import html as _html
import json
import logging
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

log = logging.getLogger(__name__)


# ── state store (SQLite) ────────────────────────────────────────────────────
def init_state(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(str(db_path))) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS seen_leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company_name TEXT,
                domain TEXT,
                contact_email TEXT,
                first_seen TEXT,
                last_seen TEXT,
                actioned INTEGER DEFAULT 0,
                priority TEXT,
                score INTEGER
            );
            CREATE INDEX IF NOT EXISTS seen_leads_domain ON seen_leads(domain);
            CREATE UNIQUE INDEX IF NOT EXISTS seen_leads_uniq
                ON seen_leads(COALESCE(domain, ''), COALESCE(contact_email, ''));
            """
        )
        conn.commit()


def is_seen(db_path: Path, *, domain: Optional[str], email: Optional[str]) -> bool:
    if not db_path.exists():
        return False
    with closing(sqlite3.connect(str(db_path))) as conn:
        row = conn.execute(
            "SELECT 1 FROM seen_leads WHERE COALESCE(domain,'')=? AND COALESCE(contact_email,'')=? LIMIT 1",
            (domain or "", email or ""),
        ).fetchone()
        return bool(row)


def mark_seen(db_path: Path, lead: Dict[str, Any]) -> None:
    with closing(sqlite3.connect(str(db_path))) as conn:
        conn.execute(
            """
            INSERT INTO seen_leads (company_name, domain, contact_email, first_seen, last_seen, priority, score)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(COALESCE(domain,''), COALESCE(contact_email,'')) DO UPDATE SET
                last_seen = excluded.last_seen,
                priority = excluded.priority,
                score = excluded.score
            """,
            (
                lead.get("company_name"),
                lead.get("domain"),
                lead.get("contact_email"),
                lead.get("first_seen"),
                lead.get("last_seen"),
                lead.get("priority"),
                lead.get("score"),
            ),
        )
        conn.commit()


# ── output writers ─────────────────────────────────────────────────────────
def _row(lead: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "rank": lead.get("rank"),
        "priority": lead.get("priority"),
        "score": lead.get("score"),
        "company_name": lead.get("company_name"),
        "website": lead.get("website"),
        "domain": lead.get("domain"),
        "industry": lead.get("industry_key"),
        "contact_name": lead.get("contact_name"),
        "contact_title": lead.get("contact_title"),
        "contact_email": lead.get("contact_email"),
        "contact_email_status": lead.get("email_status"),
        "contact_phone": lead.get("contact_phone"),
        "contact_linkedin": lead.get("contact_linkedin"),
        "address": lead.get("address"),
        "employees": lead.get("employee_count"),
        "source": lead.get("source"),
        "intent_signals": json.dumps(lead.get("intent_signals", [])[:3], ensure_ascii=False),
        "recommended_agents": ", ".join(lead.get("recommended_agents", []) or []),
        "why_omni": lead.get("why_omni", ""),
        "opener": lead.get("opener", ""),
    }


def write_csv(leads: List[Dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(_row(leads[0] if leads else {}).keys())
    if not fieldnames:
        fieldnames = ["company_name"]
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for l in leads:
            w.writerow(_row(l))


def write_json(leads: List[Dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(
            {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "count": len(leads),
                "leads": leads,
            },
            fh, indent=2, ensure_ascii=False, default=str,
        )


def write_html(leads: List[Dict[str, Any]], path: Path, *, title: str = "Omni Lead Engine — Daily Report") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = []
    body.append(f"<!doctype html><html><head><meta charset='utf-8'><title>{_html.escape(title)}</title>")
    body.append("<style>"
                "body{font-family:Inter,system-ui,-apple-system,sans-serif;max-width:1200px;margin:32px auto;padding:0 16px;color:#1a1a1a;}"
                "h1{font-size:28px;margin:0 0 4px}"
                "h2{font-size:18px;margin:32px 0 8px}"
                ".meta{color:#666;font-size:13px;margin-bottom:24px}"
                "table{width:100%;border-collapse:collapse;font-size:14px;}"
                "th,td{padding:10px 8px;text-align:left;border-bottom:1px solid #eee;vertical-align:top}"
                "th{background:#fafafa;font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:0.04em;color:#555}"
                ".high{color:#d97708;font-weight:600}.medium{color:#2563eb}.low{color:#6b7280}"
                ".intent{background:#fff7ed;border-left:3px solid #d97708;padding:8px;margin:4px 0;font-size:13px;border-radius:0 4px 4px 0;}"
                ".intent a{color:#1a1a1a;}"
                ".opener{background:#f0f9ff;border-left:3px solid #2563eb;padding:8px;margin:8px 0;font-size:13px;border-radius:0 4px 4px 0;}"
                ".pill{display:inline-block;background:#f3f4f6;border-radius:999px;padding:2px 8px;font-size:12px;margin-right:4px;}"
                "</style></head><body>")
    body.append(f"<h1>{_html.escape(title)}</h1>")
    body.append(f"<div class='meta'>{len(leads)} leads · generated {datetime.now(timezone.utc).isoformat()}</div>")
    body.append("<table><thead><tr>"
                "<th>#</th><th>Priority</th><th>Score</th><th>Company</th><th>Contact</th>"
                "<th>Email</th><th>Phone</th><th>Industry</th><th>Intent signals</th><th>Recommended Omni agents</th>"
                "</tr></thead><tbody>")
    for l in leads:
        signals_html = ""
        for s in (l.get("intent_signals") or [])[:2]:
            signals_html += f"<div class='intent'><a href='{_html.escape(s.get('url',''))}' target='_blank'>{_html.escape(s.get('text','')[:160])}…</a><br><span class='pill'>score {s.get('intent_score', 0):.2f}</span><span class='pill'>{_html.escape(', '.join(s.get('matched_keywords', [])[:3]))}</span></div>"
        opener = l.get("opener", "")
        opener_html = f"<div class='opener'>{_html.escape(opener[:240])}…</div>" if opener else ""
        agents = l.get("recommended_agents") or []
        agents_html = " ".join(f"<span class='pill'>{_html.escape(a)}</span>" for a in agents)
        body.append("<tr>"
                    f"<td>{l.get('rank', '')}</td>"
                    f"<td class='{_html.escape(l.get('priority',''))}'>{_html.escape((l.get('priority') or '').title())}</td>"
                    f"<td>{l.get('score', '')}</td>"
                    f"<td><strong>{_html.escape(l.get('company_name') or '')}</strong><br><a href='{_html.escape(l.get('website') or '')}' target='_blank'>{_html.escape(l.get('domain') or '')}</a></td>"
                    f"<td>{_html.escape(l.get('contact_name') or '')}<br><small>{_html.escape(l.get('contact_title') or '')}</small></td>"
                    f"<td>{_html.escape(l.get('contact_email') or '')}<br><small>{_html.escape(l.get('email_status') or '')}</small></td>"
                    f"<td>{_html.escape(l.get('contact_phone') or '')}</td>"
                    f"<td>{_html.escape(l.get('industry_key') or '')}</td>"
                    f"<td>{signals_html}{opener_html}</td>"
                    f"<td>{agents_html}</td>"
                    "</tr>")
    body.append("</tbody></table>")
    body.append("</body></html>")
    path.write_text("".join(body), encoding="utf-8")
