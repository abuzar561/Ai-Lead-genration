"""
Lead scoring engine.

Scores each lead 0‑100 based on configurable weighted criteria:
  • keyword_relevance  (30)  — how many target keywords appear in the content
  • urgency            (20)  — urgency language detected
  • budget_signals     (15)  — budget / payment mentions
  • platform_quality   (15)  — how "hot" the source platform typically is
  • recency            (10)  — age of the lead
  • engagement         (10)  — upvotes, likes, comments, etc.
"""

import json
import logging
import re
from datetime import datetime, timezone

from config import (
    BUDGET_KEYWORDS,
    DEFAULT_KEYWORDS,
    PLATFORM_QUALITY_SCORES,
    SCORING_WEIGHTS,
    URGENCY_KEYWORDS,
)

logger = logging.getLogger(__name__)


# ── helpers ──────────────────────────────────────────────────────────────────

def _count_matches(text: str, phrases: list[str]) -> tuple[int, list[str]]:
    """Return (count, matched_phrases) for case‑insensitive phrase search."""
    lower = text.lower()
    matched = [p for p in phrases if p.lower() in lower]
    return len(matched), matched


def _keyword_score(text: str, keywords: list[str]) -> tuple[float, list[str]]:
    """0‑1 normalised keyword relevance score."""
    count, matched = _count_matches(text, keywords)
    if not keywords:
        return 0.0, []
    # Diminishing returns: first 3 matches matter most
    raw = min(count / 3.0, 1.0)
    return raw, matched


def _urgency_score(text: str) -> tuple[float, list[str]]:
    count, matched = _count_matches(text, URGENCY_KEYWORDS)
    return min(count / 2.0, 1.0), matched


def _budget_score(text: str) -> tuple[float, list[str]]:
    count, matched = _count_matches(text, BUDGET_KEYWORDS)
    # Also look for dollar amounts
    dollar_amounts = re.findall(r"\$\d[\d,]*", text)
    if dollar_amounts:
        matched.extend(dollar_amounts)
        count += len(dollar_amounts)
    return min(count / 2.0, 1.0), matched


def _platform_score(platform: str) -> float:
    """Return 0‑1 normalised platform quality."""
    raw = PLATFORM_QUALITY_SCORES.get(
        platform.lower(), PLATFORM_QUALITY_SCORES["default"]
    )
    return raw / 100.0


def _recency_score(created_at: str | None) -> float:
    """
    Score based on how recent the lead is.
    <1 day   → 1.0
    1–3 days → 0.8
    3–7 days → 0.6
    7–14     → 0.4
    14–30    → 0.2
    >30 days → 0.1
    """
    if not created_at:
        return 0.5
    try:
        dt = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age_days = (datetime.now(timezone.utc) - dt).total_seconds() / 86400
    except Exception:
        return 0.5

    if age_days < 1:
        return 1.0
    if age_days < 3:
        return 0.8
    if age_days < 7:
        return 0.6
    if age_days < 14:
        return 0.4
    if age_days < 30:
        return 0.2
    return 0.1


def _engagement_score(
    upvotes: int = 0,
    likes: int = 0,
    comments: int = 0,
    retweets: int = 0,
) -> float:
    """Normalised engagement signal (0‑1)."""
    total = upvotes + likes + (comments * 2) + retweets
    if total <= 0:
        return 0.1  # still a small base score
    if total < 5:
        return 0.3
    if total < 20:
        return 0.6
    if total < 50:
        return 0.8
    return 1.0


# ── public API ───────────────────────────────────────────────────────────────

def score_lead(
    content: str,
    platform: str = "",
    created_at: str | None = None,
    upvotes: int = 0,
    likes: int = 0,
    comments: int = 0,
    retweets: int = 0,
    custom_keywords: list[str] | None = None,
) -> dict:
    """
    Score a single lead and return::

        {
            "score": 72,
            "breakdown": {
                "keyword_relevance": {"score": 25, "max": 30, "matched": [...]},
                "urgency":           {"score": 15, "max": 20, "matched": [...]},
                ...
            },
            "keywords_matched": ["need a website", "budget"],
        }
    """
    keywords = custom_keywords or DEFAULT_KEYWORDS
    text = f"{content}".strip()

    # ── sub‑scores (each 0‑1) ────────────────────────────────────────────
    kw_raw, kw_matched = _keyword_score(text, keywords)
    urg_raw, urg_matched = _urgency_score(text)
    bud_raw, bud_matched = _budget_score(text)
    plat_raw = _platform_score(platform)
    rec_raw = _recency_score(created_at)
    eng_raw = _engagement_score(upvotes, likes, comments, retweets)

    # ── weighted totals ──────────────────────────────────────────────────
    w = SCORING_WEIGHTS
    breakdown = {
        "keyword_relevance": {
            "score": round(kw_raw * w["keyword_relevance"], 1),
            "max": w["keyword_relevance"],
            "matched": kw_matched,
        },
        "urgency": {
            "score": round(urg_raw * w["urgency"], 1),
            "max": w["urgency"],
            "matched": urg_matched,
        },
        "budget_signals": {
            "score": round(bud_raw * w["budget_signals"], 1),
            "max": w["budget_signals"],
            "matched": bud_matched,
        },
        "platform_quality": {
            "score": round(plat_raw * w["platform_quality"], 1),
            "max": w["platform_quality"],
            "detail": platform,
        },
        "recency": {
            "score": round(rec_raw * w["recency"], 1),
            "max": w["recency"],
        },
        "engagement": {
            "score": round(eng_raw * w["engagement"], 1),
            "max": w["engagement"],
        },
    }

    total = sum(item["score"] for item in breakdown.values())
    total = max(0, min(100, round(total)))

    all_matched = list(set(kw_matched + urg_matched + bud_matched))

    logger.debug("Scored lead (%s) → %d/100", platform, total)
    return {
        "score": total,
        "breakdown": breakdown,
        "keywords_matched": all_matched,
    }


def score_and_enrich(lead: dict, custom_keywords: list[str] | None = None) -> dict:
    """
    Convenience wrapper: takes a raw lead dict (from a scraper), scores it,
    and returns the lead with `score`, `score_breakdown`, and
    `keywords_matched` fields populated.
    """
    result = score_lead(
        content=lead.get("content", "") + " " + lead.get("name", ""),
        platform=lead.get("platform", ""),
        created_at=lead.get("created_at"),
        upvotes=lead.get("upvotes", 0),
        likes=lead.get("likes", 0),
        comments=lead.get("comments", 0),
        retweets=lead.get("retweets", 0),
        custom_keywords=custom_keywords,
    )
    lead["score"] = result["score"]
    lead["score_breakdown"] = json.dumps(result["breakdown"])
    lead["keywords_matched"] = json.dumps(result["keywords_matched"])
    return lead
