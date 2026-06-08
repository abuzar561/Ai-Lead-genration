"""
Reddit Lead Scraper — Playwright-based, keyword-driven (no API key required).

Scrapes posts from lead-relevant subreddit feeds and keeps the ones whose
title/body matches the target keywords AND look like a *client* (buyer) rather
than someone offering services (seller).

Why feed-scraping instead of Reddit search?
    Reddit's search pages are bot-challenged (js_chal / recaptcha) and use a
    different DOM, returning nothing reliably. Subreddit feeds render clean
    <shreddit-post> elements, so we scrape those and filter locally.

Exposes ``scrape(keywords=...)`` returning leads in the shared pipeline format:
    {name, platform, source_url, content, created_at, upvotes, comments}
"""

import logging
import re
import time
from datetime import datetime, timezone

from playwright.sync_api import sync_playwright

logger = logging.getLogger(__name__)

# ── Configuration ────────────────────────────────────────────────────────────

# Subreddits where people post paid work / requests for these services.
LEAD_SUBREDDITS = [
    "forhire", "jobbit", "DoneDirtCheap", "slavelabour",
    "smallbusiness", "Entrepreneur", "webdev",
]

# Reddit-tuned keywords. Reddit post TITLES are short and rarely contain the
# long Facebook-style phrases (e.g. "need a website") verbatim, so we match on
# shorter, high-signal terms instead. Used when the caller passes no keywords.
REDDIT_DEFAULT_KEYWORDS = [
    # web
    "website", "web developer", "web design", "web dev", "landing page",
    "ecommerce", "e-commerce", "shopify", "wordpress", "wix", "squarespace",
    # apps / software
    "app", "mobile app", "web app", "web application", "developer", "programmer",
    "software", "saas", "mvp", "api", "full stack", "full-stack", "frontend", "backend",
    # AI / automation
    "ai", "automation", "automate", "chatbot", "chat bot", "ai agent",
    "machine learning", "n8n", "zapier", "workflow",
    # intent
    "looking for", "need", "build", "freelancer", "hire",
]

POSTS_PER_SUBREDDIT = 30
SCROLL_PAUSE        = 2.0
MAX_STALE           = 4

# Title markers that tell buyers (clients = leads) apart from sellers (competitors).
SELLER_HINTS = [
    "[for hire]", "[offer]", "[offering]", "available for", "available to",
    "i can build", "i can make", "i can create", "i'm a", "i am a", "we are a",
    "my services", "offering my", "open for work", "accepting clients", "for hire",
]
BUYER_HINTS = [
    "[hiring]", "[task]", "[request]", "[hire]", "looking for", "looking to hire",
    "need a", "need an", "need someone", "in need of", "anyone able", "anyone who can",
    "can someone", "want to hire", "searching for", "wanted", "help me build",
]


# ── Helpers ──────────────────────────────────────────────────────────────────

def _ts(epoch_or_iso):
    """Return an ISO-8601 UTC string from a shreddit created-timestamp attr."""
    if not epoch_or_iso:
        return datetime.now(timezone.utc).isoformat()
    return str(epoch_or_iso)


def _match_keywords(text: str, keywords: list[str]) -> list[str]:
    """Whole-word match so short terms ('ai', 'app') don't match 'available'."""
    low = text.lower()
    hits = []
    for k in keywords:
        kl = k.lower().strip()
        if not kl:
            continue
        if re.search(r"(?<![a-z0-9])" + re.escape(kl) + r"(?![a-z0-9])", low):
            hits.append(k)
    return hits


def classify_intent(title: str) -> str:
    """buyer = a potential client (a lead). seller = someone offering services."""
    t = (title or "").lower()
    if any(tag in t for tag in ("[hiring]", "[task]", "[request]", "[hire]")):
        return "buyer"
    if any(tag in t for tag in ("[for hire]", "[offer]", "[offering]")):
        return "seller"
    if any(h in t for h in SELLER_HINTS):
        return "seller"
    if any(h in t for h in BUYER_HINTS):
        return "buyer"
    return "unknown"


def _parse_post(el) -> dict | None:
    """Parse a post from the <shreddit-post> custom element attributes."""
    try:
        post_id   = el.get_attribute("id") or el.get_attribute("name")
        permalink = el.get_attribute("permalink") or ""
        if permalink and not permalink.startswith("http"):
            permalink = "https://www.reddit.com" + permalink

        score_raw   = el.get_attribute("score") or "0"
        comment_raw = el.get_attribute("comment-count") or "0"

        return {
            "id":           post_id,
            "title":        el.get_attribute("post-title") or "",
            "author":       el.get_attribute("author") or "",
            "permalink":    permalink,
            "score":        int(score_raw) if score_raw.lstrip("-").isdigit() else 0,
            "num_comments": int(comment_raw) if comment_raw.isdigit() else 0,
            "created_utc":  el.get_attribute("created-timestamp"),
        }
    except Exception:
        return None


def _scrape_subreddit(page, subreddit: str, limit: int) -> list[dict]:
    """Scrape up to `limit` recent posts from one subreddit feed."""
    url = f"https://www.reddit.com/r/{subreddit}/new/"
    try:
        # domcontentloaded + wait-for-posts is far faster/more reliable than
        # networkidle (Reddit keeps long-lived connections open → 30s hangs).
        page.goto(url, wait_until="domcontentloaded", timeout=30_000)
        page.wait_for_selector("shreddit-post", timeout=15_000)
        page.wait_for_timeout(1500)  # let the feed finish populating
    except Exception as e:
        logger.warning("r/%s load issue: %s — continuing", subreddit, e)

    if not page.query_selector_all("shreddit-post"):
        logger.warning("r/%s: no posts found (may not exist)", subreddit)
        return []

    seen: set[str] = set()
    posts: list[dict] = []
    stale = 0

    while len(posts) < limit:
        for el in page.query_selector_all("shreddit-post"):
            post = _parse_post(el)
            if not post:
                continue
            pid = post.get("id")
            if pid and pid not in seen:
                seen.add(pid)
                posts.append(post)

        if len(posts) >= limit:
            break

        prev = len(posts)
        page.evaluate("window.scrollBy(0, 3000)")
        try:
            page.wait_for_function(
                f"document.querySelectorAll('shreddit-post').length > {len(seen)}",
                timeout=SCROLL_PAUSE * 1000,
            )
        except Exception:
            pass
        time.sleep(0.5)

        if len(posts) == prev:
            stale += 1
            if stale >= MAX_STALE:
                break
        else:
            stale = 0

    return posts[:limit]


# ── Public API ───────────────────────────────────────────────────────────────

def scrape_reddit_leads(
    keywords=None,
    subreddits=None,
    posts_per_subreddit: int = POSTS_PER_SUBREDDIT,
    include_sellers: bool = False,
    headless: bool = True,
) -> list[dict]:
    """Scrape lead subreddits and return posts matching the keywords."""
    # Always use the Reddit-tuned base keywords, plus any extras the caller
    # supplied (Facebook-style long phrases rarely match Reddit titles, so the
    # base set is what actually drives matching here).
    extras     = keywords or []
    keywords   = list(dict.fromkeys(REDDIT_DEFAULT_KEYWORDS + list(extras)))
    subreddits = subreddits or LEAD_SUBREDDITS

    leads: list[dict] = []
    seen: set[str] = set()

    print("\n" + "=" * 60)
    print("  REDDIT LEAD SCRAPER (keyword-driven)")
    print(f"  Subreddits: {', '.join('r/'+s for s in subreddits)}")
    print(f"  Keywords:   {len(keywords)}")
    print("=" * 60)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        ctx = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 900},
            locale="en-US",
        )
        page = ctx.new_page()

        for sub in subreddits:
            print(f"\n[*] r/{sub} ...")
            try:
                posts = _scrape_subreddit(page, sub, posts_per_subreddit)
            except Exception as e:
                logger.exception("r/%s failed: %s", sub, e)
                continue

            matched = 0
            for p in posts:
                pid = p.get("id")
                if not pid or pid in seen:
                    continue
                title = p.get("title", "")
                hits = _match_keywords(title, keywords)
                if not hits:
                    continue
                intent = classify_intent(title)
                if intent == "seller" and not include_sellers:
                    continue
                seen.add(pid)
                leads.append({
                    "name":         title,
                    "platform":     "reddit",
                    "source_url":   p.get("permalink", ""),
                    "content":      title,   # body text not fetched from feed
                    "created_at":   _ts(p.get("created_utc")),
                    "upvotes":      p.get("score", 0),
                    "comments":     p.get("num_comments", 0),
                })
                matched += 1
            print(f"    matched {matched} lead(s) of {len(posts)} posts")

        browser.close()

    print(f"\n  Reddit scrape complete: {len(leads)} leads")
    logger.info("Reddit scrape complete: %d leads", len(leads))
    return leads


def scrape(keywords=None, **kwargs) -> list[dict]:
    """Alias used by ScraperManager."""
    return scrape_reddit_leads(keywords=keywords, **kwargs)
