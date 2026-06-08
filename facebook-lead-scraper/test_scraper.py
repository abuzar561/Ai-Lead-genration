"""
FACEBOOK SCRAPER — STANDALONE TEST
====================================
Run this to test the Selenium scraper WITHOUT Flask or frontend.
A real Chrome browser window will open — you can watch it work!

Usage:
    python test_scraper.py
"""

import sys
import logging
from datetime import datetime

# ── Windows-safe print (avoids cp1252 UnicodeEncodeError) ────────
def p(text):
    """Print text safely on Windows — replaces unencodable chars."""
    print(str(text).encode(sys.stdout.encoding or 'utf-8', errors='replace').decode(sys.stdout.encoding or 'utf-8', errors='replace'))

# Setup logging to console
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)

p("\n" + "=" * 65)
p("   FACEBOOK LEAD SCRAPER — DIRECT TEST")
p("   headless=False  ->  Chrome window WILL open")
p("=" * 65)

# Import the scraper
from scrapers.google_dorker import scrape_facebook_leads

# ── Test keywords (small set for a quick test) ───────────────────
TEST_KEYWORDS = [
    "need a website",
    "looking for web developer",
    "need AI automation",
]

# ── Run it ──────────────────────────────────────────────────────
start = datetime.now()

leads = scrape_facebook_leads(
    keywords=TEST_KEYWORDS,
    max_queries=3,   # 3 Google searches total
    headless=False,  # VISIBLE browser window <- key setting
)

elapsed = round((datetime.now() - start).total_seconds())

# ── Print results ────────────────────────────────────────────────
p("\n" + "=" * 65)
p(f"   RESULTS  ({elapsed}s elapsed)")
p("=" * 65)

if not leads:
    p("\n  [!]  No leads found. Possible reasons:")
    p("     1. Google showed a CAPTCHA — check the browser window")
    p("        and solve it manually (the script waits up to 120s)")
    p("     2. Google blocked the request (try again in a few minutes)")
    p("     3. The search terms returned no Facebook results")
    p("\n  Tip: Watch the browser while it runs to diagnose issues.\n")
else:
    p(f"\n  [OK]  {len(leads)} unique lead(s) found!\n")
    for i, lead in enumerate(leads, 1):
        p(f"  -- Lead #{i} --")
        p(f"     Title:    {lead['name'][:80]}")
        p(f"     Platform: {lead['platform']}")
        p(f"     URL:      {lead['source_url'][:100]}")
        content = lead.get('content', '').strip()
        if content:
            p(f"     Snippet:  {content[:150]}")
        p("")

p(f"  Total: {len(leads)} lead(s) found in {elapsed}s")
p("=" * 65 + "\n")
