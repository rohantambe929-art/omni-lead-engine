"""Social listening source — Reddit + HackerNews by default, X optional.

Pulls recent public posts matching the ICP's intent keywords, then asks an LLM
to score each post for genuine purchase intent (vs generic discussion). Posts
that score above the threshold are attached as ``extras['intent_signals']`` to
the SourceHit returned for the company.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Dict, Iterable, List, Optional

from ..config import Config
from . import Source, SourceHit

log = logging.getLogger(__name__)


# ── Reddit public JSON ──────────────────────────────────────────────────────
def fetch_reddit(subreddit: str, limit: int = 50) -> List[Dict]:
    try:
        import requests
    except ImportError:
        return []
    ua = os.environ.get("REDDIT_USER_AGENT", "omni-lead-engine/0.1")
    try:
        r = requests.get(
            f"https://www.reddit.com/r/{subreddit}/new.json",
            params={"limit": str(limit)},
            headers={"User-Agent": ua},
            timeout=20,
        )
        if r.status_code != 200:
            return []
        return (r.json() or {}).get("data", {}).get("children", []) or []
    except Exception as e:  # noqa: BLE001
        log.warning("[social/reddit] r/%s failed: %s", subreddit, e)
        return []


# ── HackerNews (Algolia public API, no key) ────────────────────────────────
def fetch_hn(query: str, hits: int = 50) -> List[Dict]:
    try:
        import requests
    except ImportError:
        return []
    try:
        r = requests.get(
            "https://hn.algolia.com/api/v1/search",
            params={"query": query, "tags": "story", "hitsPerPage": str(hits)},
            timeout=20,
        )
        if r.status_code != 200:
            return []
        return r.json().get("hits", []) or []
    except Exception as e:  # noqa: BLE001
        log.warning("[social/hn] '%s' failed: %s", query, e)
        return []


# ── LLM intent scoring ─────────────────────────────────────────────────────
def _score_text_with_llm(text: str, llm_cfg: Dict) -> float:
    """Return 0..1 probability that `text` expresses B2B purchase intent for Omni."""
    if not text or not os.environ.get("OPENAI_API_KEY") and not os.environ.get("ANTHROPIC_API_KEY"):
        return 0.0
    try:
        if os.environ.get("OPENAI_API_KEY"):
            from openai import OpenAI  # type: ignore
            client = OpenAI()
            prompt = (
                "You are a B2B sales-intent classifier. Score the post from 0.0 to 1.0 "
                "for how strongly it expresses an active evaluation or need for an AI "
                "agent / answering service / scheduling / after-hours call handling "
                "for a small business (HVAC, plumbing, dental, legal, accounting, etc.). "
                "Generic discussion = 0.0. Explicit 'we need X' = 0.9-1.0. Reply with ONLY a number."
            )
            resp = client.chat.completions.create(
                model=llm_cfg.get("model", "gpt-4o-mini"),
                messages=[{"role": "system", "content": prompt},
                          {"role": "user", "content": text[:1500]}],
                temperature=llm_cfg.get("temperature", 0.2),
                max_tokens=8,
            )
            val = (resp.choices[0].message.content or "0").strip()
        else:
            from anthropic import Anthropic  # type: ignore
            client = Anthropic()
            prompt = (
                "Score 0.0-1.0 for B2B purchase intent for AI agent / answering / "
                "scheduling. Reply with ONLY a number."
            )
            msg = client.messages.create(
                model="claude-3-5-sonnet-latest",
                max_tokens=8,
                messages=[{"role": "user", "content": prompt + "\n\n" + text[:1500]}],
            )
            val = (msg.content[0].text or "0").strip()
        m = re.search(r"(0(?:\.\d+)?|1(?:\.0+)?)", val)
        return float(m.group(1)) if m else 0.0
    except Exception as e:  # noqa: BLE001
        log.warning("[social/llm] scoring failed: %s", e)
        return 0.0


class SocialSource(Source):
    name = "social"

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
        sl_cfg = self.config.icp.get("social_listen", {})
        if not sl_cfg.get("enabled", False):
            return []

        keywords: List[str] = list(sl_cfg.get("intent_keywords", {}).get("high", [])) + \
                              list(sl_cfg.get("intent_keywords", {}).get("medium", []))
        if not keywords:
            keywords = ["missed calls", "voice AI", "answering service", "front desk"]
        threshold = float(sl_cfg.get("llm_score_threshold", 0.65))
        llm_cfg = self.config.sources.get("llm", {"model": "gpt-4o-mini", "temperature": 0.2})

        # Map industry → subreddits
        sub_map: Dict[str, List[str]] = sl_cfg.get("subreddits", {}) or {}
        subs = sub_map.get(industry_key) if isinstance(sub_map, dict) else None
        if not subs and isinstance(sub_map, dict):
            subs = sub_map.get("general", [])
        if not subs:
            subs = ["smallbusiness"]

        all_posts: List[Dict] = []
        for sub in subs[:3]:
            all_posts.extend(fetch_reddit(sub, limit=sl_cfg.get("posts_per_subreddit", 50)))
        for kw in keywords[:5]:
            all_posts.extend(fetch_hn(kw, hits=30))

        signals: List[Dict] = []
        for p in all_posts:
            if isinstance(p, dict) and "data" in p:
                d = p["data"]
                text = f"{d.get('title','')}\n{d.get('selftext','')}"
                url = "https://reddit.com" + d.get("permalink", "")
                author = d.get("author", "")
            else:
                text = p.get("title", "") or ""
                url = p.get("url") or f"https://news.ycombinator.com/item?id={p.get('objectID','')}"
                author = p.get("author", "")
            text_l = text.lower()
            matched = [k for k in keywords if k.lower() in text_l]
            if not matched:
                continue
            score = _score_text_with_llm(text, llm_cfg)
            if score >= threshold:
                signals.append(
                    {
                        "text": text[:280],
                        "url": url,
                        "author": author,
                        "matched_keywords": matched,
                        "intent_score": score,
                    }
                )

        if not signals:
            return []

        # Group all signals into one synthetic SourceHit per industry, so the
        # pipeline can attach them to multiple matching companies downstream.
        top = sorted(signals, key=lambda s: s["intent_score"], reverse=True)[:10]
        return [
            SourceHit(
                company_name=f"[social-intent:{industry_key}]",
                source=self.name,
                description=f"{len(signals)} intent signals in the last 7 days for {industry_label}",
                extras={"industry_key": industry_key, "intent_signals": top},
            )
        ]
