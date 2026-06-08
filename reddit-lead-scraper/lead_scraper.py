"""
Reddit Lead Scraper -- keyword-driven (same idea as the Facebook lead scraper).

You give it a list of keywords (signals that someone needs AI / web / dev
services). It scrapes posts from lead-relevant subreddits and keeps only the
posts whose title or body matches your keywords -- those are your leads.

Why feed-scraping instead of Reddit search?
    Reddit's search pages are bot-challenged (js_chal / recaptcha) and use a
    different DOM, so they return nothing reliably. Subreddit feeds (hot/new/
    top) render clean <shreddit-post> elements, so we scrape those and filter
    locally by keyword. Same result, far more reliable.

Usage:
    python lead_scraper.py
    python lead_scraper.py --keywords "need a website,looking for developer"
    python lead_scraper.py --subreddits forhire,jobbit --limit 50 --sort new
    python lead_scraper.py --bodies          # also fetch post body text (slower, better matching)
    python lead_scraper.py --show            # watch the browser
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

# Windows consoles default to cp1252 and crash on emoji/non-Latin post titles.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from scraper import (
    scrape_posts,
    scrape_comments_for_post,  # reused only when --bodies is on (visits post page)
    save_json,
    save_csv,
    save_sqlite,
    make_output_dir,
    _make_browser_ctx,
)
from playwright.sync_api import sync_playwright


# ── Defaults ──────────────────────────────────────────────────────────────────

# Signals that someone is looking for the services we sell.
DEFAULT_KEYWORDS = [
    # web
    "need a website", "build a website", "looking for a web developer",
    "web developer", "web design", "website for my business", "redesign my website",
    "landing page", "ecommerce", "e-commerce", "shopify", "wordpress",
    "wix", "squarespace",
    # apps / software
    "need an app", "build an app", "mobile app", "web app", "web application",
    "software developer", "need a developer", "need a programmer", "hire a developer",
    "saas", "mvp", "api integration",
    # AI / automation
    "ai automation", "automate", "chatbot", "ai agent", "ai integration",
    "machine learning", "need ai", "ai tool", "workflow automation", "n8n", "zapier",
    # generic intent
    "looking for someone to build", "looking to hire", "freelancer",
]

# Subreddits where people post paid work / requests for these services.
LEAD_SUBREDDITS = [
    "forhire", "jobbit", "DoneDirtCheap", "slavelabour", "hiring",
    "freelance", "smallbusiness", "Entrepreneur", "startups",
    "webdev", "web_design", "SaaS", "Business_Ideas",
]


# Title markers that tell buyers (clients = leads) apart from sellers (competitors).
BUYER_HINTS = [
    "[hiring]", "[task]", "[request]", "[hire]", "looking for", "looking to hire",
    "need a", "need an", "need someone", "in need of", "anyone able", "anyone who can",
    "can someone", "want to hire", "searching for", "wanted", "help me build",
]
SELLER_HINTS = [
    "[for hire]", "[offer]", "[offering]", "available for", "available to",
    "i can build", "i can make", "i can create", "i'm a", "i am a", "we are a",
    "my services", "offering my", "open for work", "accepting clients", "for hire",
]


def classify_intent(title: str) -> str:
    """buyer = a potential client (a lead). seller = someone offering services."""
    t = (title or "").lower()
    # Bracket tags are the strongest signal on r/forhire, r/DoneDirtCheap, etc.
    if any(tag in t for tag in ("[hiring]", "[task]", "[request]", "[hire]")):
        return "buyer"
    if any(tag in t for tag in ("[for hire]", "[offer]", "[offering]")):
        return "seller"
    # Fall back to phrasing
    if any(h in t for h in SELLER_HINTS):
        return "seller"
    if any(h in t for h in BUYER_HINTS):
        return "buyer"
    return "unknown"


# ── Core ──────────────────────────────────────────────────────────────────────

def _match(text: str, keywords: list[str]) -> list[str]:
    low = text.lower()
    return [k for k in keywords if k.lower() in low]


def _fetch_bodies(leads: list[dict], headless: bool) -> None:
    """Visit each lead's page to fill in selftext (in place). Slower but richer."""
    if not leads:
        return
    print(f"\n[*] Fetching post bodies for {len(leads)} leads (slower) ...")
    with sync_playwright() as pw:
        browser, ctx = _make_browser_ctx(pw, headless)
        page = ctx.new_page()
        for lead in leads:
            try:
                page.goto(lead["permalink"], wait_until="domcontentloaded", timeout=25_000)
                el = page.query_selector("shreddit-post")
                body = page.query_selector("div[slot='text-body'], div[property='schema:articleBody']")
                if body:
                    lead["selftext"] = (body.inner_text() or "").strip() or lead.get("selftext")
            except Exception:
                pass
        browser.close()


def find_leads(
    keywords: list[str],
    subreddits: list[str],
    sort: str = "new",
    limit: int = 30,
    time_filter: str = "week",
    headless: bool = True,
    fetch_bodies: bool = False,
    include_sellers: bool = False,
) -> list[dict]:
    """Scrape feeds from each subreddit and keep posts matching the keywords."""
    seen: set[str] = set()
    leads: list[dict] = []

    for sub in subreddits:
        print(f"\n-- r/{sub} --")
        try:
            posts = scrape_posts(
                subreddit=sub, sort=sort, limit=limit,
                time_filter=time_filter, headless=headless,
            )
        except Exception as e:
            print(f"  [warn] r/{sub} failed: {e}")
            continue

        matched_here = 0
        dropped_sellers = 0
        for p in posts:
            pid = p.get("id")
            if not pid or pid in seen:
                continue
            text = f"{p.get('title') or ''} {p.get('selftext') or ''}"
            hits = _match(text, keywords)
            if not hits:
                continue
            intent = classify_intent(p.get("title") or "")
            if intent == "seller" and not include_sellers:
                dropped_sellers += 1
                continue
            seen.add(pid)
            p["keywords_matched"] = hits
            p["intent"] = intent
            p["source_subreddit"] = f"r/{sub}"
            leads.append(p)
            matched_here += 1
        print(f"  matched {matched_here} lead(s) of {len(posts)} posts "
              f"({dropped_sellers} seller posts skipped)")

    # Optional second pass: enrich with body text, then re-match to catch
    # leads whose keyword only appears in the body (not the title).
    if fetch_bodies:
        _fetch_bodies(leads, headless)
        for lead in leads:
            text = f"{lead.get('title') or ''} {lead.get('selftext') or ''}"
            lead["keywords_matched"] = _match(text, keywords) or lead["keywords_matched"]

    # Sort hottest first
    leads.sort(key=lambda x: (x.get("score") or 0), reverse=True)
    return leads


# ── CLI ───────────────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Reddit keyword lead scraper (Playwright, no API key).",
    )
    ap.add_argument("--keywords", help="Comma-separated keywords (default: built-in lead set)")
    ap.add_argument("--subreddits", help="Comma-separated subreddits (default: built-in lead set)")
    ap.add_argument("--limit", type=int, default=30, help="Posts to scan per subreddit (default 30)")
    ap.add_argument("--sort", choices=["hot", "new", "top", "rising"], default="new")
    ap.add_argument("--time", dest="time_filter",
                    choices=["hour", "day", "week", "month", "year", "all"], default="week")
    ap.add_argument("--bodies", action="store_true",
                    help="Also fetch each post's body text for better matching (slower)")
    ap.add_argument("--include-sellers", action="store_true", dest="include_sellers",
                    help="Also keep 'for hire'/'offer' posts (default: only clients/buyers)")
    ap.add_argument("--format", choices=["json", "csv", "both", "all"], default="both")
    ap.add_argument("--show", action="store_true", help="Show the browser window")
    args = ap.parse_args()

    keywords = ([k.strip() for k in args.keywords.split(",") if k.strip()]
                if args.keywords else DEFAULT_KEYWORDS)
    subreddits = ([s.strip().lstrip("r/") for s in args.subreddits.split(",") if s.strip()]
                  if args.subreddits else LEAD_SUBREDDITS)
    headless = not args.show

    print("=" * 62)
    print("  REDDIT LEAD SCRAPER  (keyword-driven)")
    print(f"  Keywords   : {len(keywords)}  (e.g. {', '.join(keywords[:4])} ...)")
    print(f"  Subreddits : {', '.join('r/'+s for s in subreddits)}")
    print(f"  Sort/limit : {args.sort} / {args.limit} per subreddit")
    print(f"  Bodies     : {'yes' if args.bodies else 'no (title-only match)'}")
    print(f"  Audience   : {'buyers + sellers' if args.include_sellers else 'clients/buyers only'}")
    print("=" * 62)

    start = datetime.now()
    leads = find_leads(
        keywords=keywords, subreddits=subreddits, sort=args.sort,
        limit=args.limit, time_filter=args.time_filter,
        headless=headless, fetch_bodies=args.bodies,
        include_sellers=args.include_sellers,
    )
    elapsed = round((datetime.now() - start).total_seconds())

    print("\n" + "=" * 62)
    print(f"  FOUND {len(leads)} LEADS  in {elapsed}s")
    print("=" * 62)
    for i, l in enumerate(leads[:15], 1):
        print(f"\n  [{i}] {(l.get('title') or '')[:70]}")
        print(f"      {l.get('source_subreddit')} | {l.get('intent')} | score {l.get('score')} | "
              f"matched: {', '.join(l['keywords_matched'][:4])}")
        print(f"      {l.get('permalink')}")

    out = make_output_dir("leads")
    if args.format in ("json", "both", "all"):
        save_json(leads, out / "leads.json")
    if args.format in ("csv", "both", "all"):
        save_csv(leads, out / "leads.csv")
    if args.format == "all":
        save_sqlite(leads, [], out / "leads.db")
    print(f"\n[OK] Saved to {out.resolve()}\n")


if __name__ == "__main__":
    main()
