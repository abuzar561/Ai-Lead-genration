"""
Scrapers package — orchestrates scraper modules.

Currently supports: Facebook (via Google Dorking)

Usage::

    from scrapers import ScraperManager

    manager = ScraperManager()
    leads = manager.run_all(keywords=["need a website"])
    leads = manager.run_platform("facebook", keywords=["need AI"])
"""

import json
import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any

from config import DEFAULT_KEYWORDS

logger = logging.getLogger(__name__)

# ── import individual scrapers ───────────────────────────────────────────────
from scrapers import google_dorker
from scrapers import reddit_scraper


# ── ScraperManager ──────────────────────────────────────────────────────────

class ScraperManager:
    """
    Central orchestrator for all scraping modules.

    Tracks scraping state (running / idle), dispatches to the right
    scraper, and provides a unified interface for the API layer.

    Facebook only (via Google Dorking).
    """

    # Map platform names → scraper modules
    SCRAPERS = {
        "facebook": google_dorker,
        "reddit":   reddit_scraper,
    }

    def __init__(self) -> None:
        self._status: dict[str, Any] = {
            "running": False,
            "current_platform": None,
            "platforms_completed": [],
            "platforms_remaining": [],
            "total_leads_found": 0,
            "started_at": None,
            "finished_at": None,
            "errors": [],
        }
        self._lock = threading.Lock()

    # ── status ───────────────────────────────────────────────────────────

    @property
    def status(self) -> dict:
        with self._lock:
            return dict(self._status)

    def _set_status(self, **kwargs: Any) -> None:
        with self._lock:
            self._status.update(kwargs)

    # ── run one platform ─────────────────────────────────────────────────

    def run_platform(
        self,
        platform: str,
        keywords: list[str] | None = None,
        keywords_by_platform: dict[str, list[str]] | None = None,
    ) -> list[dict]:
        """Scrape a single platform and return raw leads."""
        scraper = self.SCRAPERS.get(platform)
        if scraper is None:
            logger.error("Unknown platform: %s", platform)
            return []

        # Prefer this platform's own keywords, else the shared list, else defaults.
        platform_kw = (keywords_by_platform or {}).get(platform)
        kw = platform_kw or keywords or DEFAULT_KEYWORDS
        logger.info("▶ Scraping %s with %d keywords …", platform, len(kw))

        try:
            # Each scraper module exposes a scrape() alias
            leads = scraper.scrape(keywords=kw)
            logger.info("  ✓ %s returned %d leads", platform, len(leads))
            return leads
        except Exception as exc:
            logger.exception("  ✗ %s error: %s", platform, exc)
            with self._lock:
                self._status["errors"].append(
                    {"platform": platform, "error": str(exc)}
                )
            return []

    # ── run all platforms ────────────────────────────────────────────────

    def run_all(
        self,
        keywords: list[str] | None = None,
        platforms: list[str] | None = None,
        keywords_by_platform: dict[str, list[str]] | None = None,
    ) -> list[dict]:
        """
        Run scrapers for all (or selected) platforms sequentially.
        Updates internal status as it goes.
        """
        target = platforms or list(self.SCRAPERS.keys())
        kw = keywords or DEFAULT_KEYWORDS

        self._set_status(
            running=True,
            current_platform=None,
            platforms_completed=[],
            platforms_remaining=list(target),
            total_leads_found=0,
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=None,
            errors=[],
        )

        all_leads: list[dict] = []

        for plat in target:
            self._set_status(
                current_platform=plat,
                platforms_remaining=[
                    p for p in target
                    if p not in self._status["platforms_completed"] and p != plat
                ],
            )

            leads = self.run_platform(plat, kw, keywords_by_platform)
            all_leads.extend(leads)

            with self._lock:
                self._status["platforms_completed"].append(plat)
                self._status["total_leads_found"] = len(all_leads)

        self._set_status(
            running=False,
            current_platform=None,
            platforms_remaining=[],
            finished_at=datetime.now(timezone.utc).isoformat(),
        )

        # Deduplicate by source_url
        seen: set[str] = set()
        unique: list[dict] = []
        for lead in all_leads:
            url = lead.get("source_url", "")
            if url not in seen:
                seen.add(url)
                unique.append(lead)

        logger.info("═══ Scrape complete: %d unique leads from %d platforms ═══",
                     len(unique), len(target))
        return unique

    # ── async wrapper ────────────────────────────────────────────────────

    def run_all_async(
        self,
        keywords: list[str] | None = None,
        platforms: list[str] | None = None,
        keywords_by_platform: dict[str, list[str]] | None = None,
        callback: Any = None,
    ) -> threading.Thread:
        """
        Run scraping in a background thread. Optionally call `callback(leads)`
        when complete.
        """
        def _worker():
            leads = self.run_all(keywords, platforms, keywords_by_platform)
            if callback:
                callback(leads)

        t = threading.Thread(target=_worker, daemon=True)
        t.start()
        return t
