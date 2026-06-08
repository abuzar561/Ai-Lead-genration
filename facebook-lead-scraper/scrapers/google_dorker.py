"""
Facebook Lead Scraper — Selenium-based Google Dorking.

Uses a REAL browser (Chrome, headless=OFF by default) to search Google
for Facebook posts/groups where people are looking for AI automation
or web development services.

The browser is visible so you can watch it working.
"""

import json
import logging
import random
import re
import time
from datetime import datetime, timezone
from urllib.parse import quote_plus, urlparse

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException
from webdriver_manager.chrome import ChromeDriverManager

from config import DEFAULT_KEYWORDS, GOOGLE_CONFIG

logger = logging.getLogger(__name__)


def _clean(text: str) -> str:
    """Remove/replace characters that break Windows cp1252 console output
    (e.g. private-use Unicode, certain emoji from Facebook snippets)."""
    if not text:
        return ""
    # Replace characters outside the Basic Multilingual Plane (> U+FFFF)
    # and private-use area (U+E000–U+F8FF) that Windows terminals can't display
    return "".join(
        c if ord(c) < 0xE000 or 0xF900 <= ord(c) <= 0xFFFF else "?"
        for c in text
    )


# ── Browser setup ────────────────────────────────────────────────────────────

def create_driver(headless=False):
    """Create a Chrome WebDriver instance.
    
    Args:
        headless: If False (default), browser window is VISIBLE so you can watch.
                  If True, runs in background (no window).
    """
    options = Options()
    
    if headless:
        options.add_argument("--headless=new")
    
    # Make it look like a real browser
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--disable-infobars")
    options.add_argument("--window-size=1280,900")
    options.add_argument("--lang=en-US")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    
    # Random user agent
    user_agents = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:127.0) Gecko/20100101 Firefox/127.0",
    ]
    options.add_argument(f"--user-agent={random.choice(user_agents)}")
    
    try:
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
    except Exception:
        # Fallback: try without webdriver-manager
        driver = webdriver.Chrome(options=options)
    
    # Remove webdriver detection
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
        "source": """
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            window.chrome = { runtime: {} };
        """
    })
    
    return driver


# ── Google Search with Selenium ──────────────────────────────────────────────

def search_google_selenium(driver, query, num_results=10, headless=False):
    """
    Search Google using Selenium and return parsed results.

    Returns list of: {"title", "url", "snippet", "platform_detected", "domain"}
    """
    results = []
    
    try:
        # Go to Google
        search_url = f"https://www.google.com/search?q={quote_plus(query)}&num={num_results}&hl=en"
        logger.info("Searching: %s", query)
        print(f"  [SEARCH] {query}")
        
        driver.get(search_url)
        
        # Wait for results to load
        time.sleep(random.uniform(2, 4))
        
        # Check for CAPTCHA
        page_source = driver.page_source.lower()
        if "captcha" in page_source or "unusual traffic" in page_source:
            if headless:
                # No window to solve it in — don't hang the request, skip fast.
                print("  [WARNING] Google CAPTCHA detected in headless mode — skipping this query.")
                print("            Tip: set GOOGLE_CONFIG['headless'] = False to solve it manually.")
                logger.warning("CAPTCHA detected (headless) — skipping query")
                return []
            print("  [WARNING] Google CAPTCHA detected! Solve it in the browser window...")
            logger.warning("CAPTCHA detected — waiting for manual solve")
            # Wait up to 120 seconds for user to solve CAPTCHA
            try:
                WebDriverWait(driver, 120).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, "div.g, div.tF2Cxc"))
                )
                print("  [OK] CAPTCHA solved! Continuing...")
            except TimeoutException:
                print("  [ERROR] CAPTCHA timeout — skipping this query")
                return []
        
        # Check for consent page (Google cookie consent)
        try:
            consent_btn = driver.find_elements(By.CSS_SELECTOR, "button[id*='accept'], button[id*='agree'], form[action*='consent'] button")
            if consent_btn:
                consent_btn[0].click()
                time.sleep(2)
        except Exception:
            pass
        
        # Parse results from page source
        soup = BeautifulSoup(driver.page_source, "lxml")
        
        # Try multiple selectors for Google results
        result_blocks = soup.select("div.g, div.tF2Cxc, div.kvH3mc, div.MjjYud div.g")
        
        if not result_blocks:
            # Try alternative: search for all links with h3
            result_blocks = soup.select("div:has(> a > h3)")
        
        for block in result_blocks:
            try:
                # Find link
                link_tag = block.select_one("a[href]")
                title_tag = block.select_one("h3")
                
                if not link_tag or not title_tag:
                    continue
                
                href = link_tag.get("href", "")
                
                # Skip Google internal links
                if not href.startswith("http") or "google.com" in href:
                    continue
                
                title = _clean(title_tag.get_text(strip=True))
                if not title:
                    continue
                
                # Get snippet
                snippet = ""
                snippet_selectors = [
                    "div.VwiC3b", "span.aCOpRe", "div.IsZvec",
                    "div[data-sncf]", "div.kb0PBd", "span.st"
                ]
                for sel in snippet_selectors:
                    snippet_tag = block.select_one(sel)
                    if snippet_tag:
                        snippet = _clean(snippet_tag.get_text(strip=True))
                        break
                
                # Detect platform
                domain = urlparse(href).netloc.lower()
                platform = _detect_platform(domain)
                
                results.append({
                    "title": title,
                    "url": href,
                    "snippet": snippet,
                    "platform_detected": platform,
                    "domain": domain,
                })
                
            except Exception as e:
                logger.debug("Error parsing result: %s", e)
                continue
        
        print(f"  [FOUND] {len(results)} results for: {query[:60]}")
        logger.info("  Found %d results", len(results))
        
    except WebDriverException as e:
        logger.error("Browser error: %s", e)
        print(f"  [ERROR] Browser error: {e}")
    except Exception as e:
        logger.error("Search error: %s", e)
        print(f"  [ERROR] {e}")
    
    return results


def _detect_platform(domain):
    """Guess the source platform from URL domain."""
    mapping = {
        "facebook.com": "facebook",
        "fb.com": "facebook",
        "reddit.com": "reddit",
        "twitter.com": "twitter",
        "x.com": "twitter",
        "upwork.com": "upwork",
        "fiverr.com": "fiverr",
        "craigslist.org": "craigslist",
        "linkedin.com": "linkedin",
    }
    for key, val in mapping.items():
        if key in domain:
            return val
    return "web"


# ── Facebook-specific dork queries ──────────────────────────────────────────

def _build_facebook_dorks(keywords):
    """Build Google dork queries targeting Facebook posts/groups."""
    dorks = []
    for kw in keywords:
        dorks.append(f'"{kw}" site:facebook.com')
    
    # Add high-value meta dorks
    dorks.extend([
        '"looking for" "web developer" site:facebook.com',
        '"need website" site:facebook.com',
        '"AI automation" "looking for" site:facebook.com',
        '"need chatbot" OR "build chatbot" site:facebook.com',
        '"hire developer" site:facebook.com/groups',
        '"looking for someone" "website" site:facebook.com',
        '"need a developer" OR "need a programmer" site:facebook.com',
        '"web application" "need" site:facebook.com',
        '"automate" "business" site:facebook.com/groups',
    ])
    return dorks


# ── Public API ───────────────────────────────────────────────────────────────

def scrape_facebook_leads(keywords=None, max_queries=None, headless=None):
    """
    Use Google dorking (via Selenium) to find Facebook posts where
    someone is looking for AI / web-dev services.

    Args:
        keywords: List of keywords to search. Uses defaults if None.
        max_queries: Max number of Google searches to perform.
                     Defaults to GOOGLE_CONFIG['max_queries'].
        headless: If True, Chrome runs hidden; if False, the window is visible.
                  Defaults to GOOGLE_CONFIG['headless'] when not specified.

    Returns:
        List of lead dicts with: name, platform, source_url, content, created_at
    """
    if headless is None:
        headless = GOOGLE_CONFIG.get("headless", True)
    if max_queries is None:
        max_queries = GOOGLE_CONFIG.get("max_queries", 5)
    keywords = keywords or DEFAULT_KEYWORDS[:5]
    dorks = _build_facebook_dorks(keywords)[:max_queries]
    all_leads = []
    
    print("\n" + "=" * 60)
    print("  FACEBOOK LEAD SCRAPER")
    print(f"  Mode: {'Headless' if headless else 'VISIBLE BROWSER'}")
    print(f"  Queries: {len(dorks)}")
    print(f"  Keywords: {', '.join(keywords[:5])}")
    print("=" * 60 + "\n")
    
    # Create browser
    print("[*] Launching Chrome browser...")
    driver = create_driver(headless=headless)
    
    try:
        for i, query in enumerate(dorks, 1):
            print(f"\n[{i}/{len(dorks)}] Searching Google...")
            
            results = search_google_selenium(driver, query, headless=headless)
            
            for r in results:
                all_leads.append({
                    "name": r["title"],
                    "platform": r.get("platform_detected", "facebook"),
                    "source_url": r["url"],
                    "content": r["snippet"],
                    "created_at": datetime.now(timezone.utc).isoformat(),
                })
            
            # Random delay between searches
            if i < len(dorks):
                delay = random.uniform(
                    GOOGLE_CONFIG.get("delay_min", 3),
                    GOOGLE_CONFIG.get("delay_max", 6),
                )
                print(f"  [WAIT] Waiting {delay:.1f}s before next search...")
                time.sleep(delay)
    
    finally:
        print("\n[*] Closing browser...")
        driver.quit()
    
    # Deduplicate by URL
    seen = set()
    unique = []
    for lead in all_leads:
        if lead["source_url"] not in seen:
            seen.add(lead["source_url"])
            unique.append(lead)
    
    print(f"\n{'=' * 60}")
    print(f"  SCRAPE COMPLETE!")
    print(f"  Total results: {len(all_leads)}")
    print(f"  Unique leads:  {len(unique)}")
    print(f"{'=' * 60}\n")
    
    return unique


def scrape(keywords=None, max_queries=None, headless=None):
    """Alias for scrape_facebook_leads (uses GOOGLE_CONFIG defaults)."""
    return scrape_facebook_leads(keywords, max_queries, headless)


# ── Direct test ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    print("\n" + "#" * 60)
    print("  RUNNING FACEBOOK SCRAPER TEST")
    print("  Browser will open — you can watch it work!")
    print("#" * 60)
    
    # Test with a few keywords
    test_keywords = [
        "need AI automation",
        "looking for web developer",
        "build me a website",
    ]
    
    leads = scrape_facebook_leads(
        keywords=test_keywords,
        max_queries=3,
        headless=False,  # VISIBLE browser
    )
    
    print("\n--- RESULTS ---")
    for i, lead in enumerate(leads, 1):
        print(f"\n  Lead #{i}:")
        print(f"    Title:    {lead['name'][:80]}")
        print(f"    Platform: {lead['platform']}")
        print(f"    URL:      {lead['source_url'][:100]}")
        print(f"    Content:  {lead['content'][:120]}")
    
    if not leads:
        print("\n  No leads found. This could mean:")
        print("  - Google showed a CAPTCHA (check the browser window)")
        print("  - The keywords need adjustment")
        print("  - Google blocked the request")
    
    print(f"\n  Total: {len(leads)} leads found")
