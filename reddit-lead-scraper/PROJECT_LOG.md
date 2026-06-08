# Reddit Scraper -- Project Log & Documentation

> Last updated: 2026-06-05
> Location: C:\Users\msn\reddit_scraper\

---

## What Was Built

A no-authentication Reddit scraper using Python + Playwright (headless Chromium).
- Scrapes posts and comments from any subreddit
- Supports multi-subreddit runs in one command
- Outputs to JSON, CSV, and SQLite
- Progress bars via tqdm
- No Reddit API key required

---

## File Structure

```
reddit_scraper/
+-- scraper.py          # Main scraper (v3)
+-- requirements.txt    # playwright, tqdm
+-- README.md           # Usage guide
+-- PROJECT_LOG.md      # This file
+-- debug_reddit.py     # Debug/diagnostic script (can delete)
+-- output/             # All scraped results saved here
    +-- <sub>_<timestamp>/
        +-- posts.json
        +-- posts.csv
        +-- reddit.db
```

---

## Setup

```powershell
pip install playwright tqdm
python -m playwright install chromium
```

---

## Usage

```powershell
# Basic -- 25 hot posts from r/python
python scraper.py python

# Multiple subreddits
python scraper.py python datascience worldnews --limit 50

# Top posts this week with comments
python scraper.py python --limit 30 --sort top --time week --comments

# Search query
python scraper.py programming --search "machine learning" --limit 25

# All output formats (JSON + CSV + SQLite)
python scraper.py python --limit 100 --format all

# Show browser window (non-headless, good for debugging)
python scraper.py python --show
```

### All CLI Arguments

| Argument  | Default | Description                                  |
|-----------|---------|----------------------------------------------|
| subreddits| required| One or more subreddit names                  |
| --limit   | 25      | Posts per subreddit (max 500)                |
| --sort    | hot     | hot, new, top, rising, controversial         |
| --time    | all     | hour, day, week, month, year, all            |
| --search  | --      | Search query                                 |
| --comments| off     | Fetch comments per post                      |
| --format  | both    | json, csv, sqlite, all                       |
| --show    | off     | Show browser window                          |
| --delay   | 2.0     | Scroll pause in seconds                      |

---

## Architecture

```
main()
 +-- scrape_posts(subreddit, ...)          # One sync_playwright() per subreddit
 |    +-- Playwright: networkidle wait
 |    +-- query_selector_all("shreddit-post")
 |    +-- parse_post_from_shreddit(el)     # Read DOM attributes
 |    +-- Auto-scroll loop until limit hit
 |
 +-- scrape_comments_for_posts(posts, ...) # One sync_playwright() for all comments
      +-- scrape_comments_for_post(post, page)
           +-- page.goto(permalink)
           +-- Intercept network JSON responses
           +-- _extract_network_comments()
```

### Key Design Decisions

| Decision                                          | Reason                                                         |
|---------------------------------------------------|----------------------------------------------------------------|
| wait_until="networkidle"                          | Reddit renders via JS challenge + SSR; domcontentloaded fires too early |
| Each scrape_posts() owns its own sync_playwright()| Shared context caused 0 posts bug (browser state contamination)|
| DOM parsing via shreddit-post attributes          | Reddit new architecture; no public JSON API unauthenticated    |
| Network interception for comments                 | Comment data only available via JSON responses on page load    |

---

## Bugs Found & Fixed During Development

### Bug 1 -- Reddit blocked unauthenticated JSON API (HTTP 403)
- Symptom: requests.get("reddit.com/r/python/hot.json") -> 403
- Fix: Switched from requests to Playwright (headless browser)

### Bug 2 -- domcontentloaded fires before posts render
- Symptom: 0 posts collected every run despite elements existing
- Fix: Changed to wait_until="networkidle" -- waits for JS challenge resolution and full SSR render

### Bug 3 -- Shared sync_playwright() context caused 0 posts
- Symptom: Debug script (own context) worked; main scraper (shared context) got 0 posts
- Fix: Each scrape_posts() call creates its own "with sync_playwright() as pw:" block

### Bug 4 -- parse_post_from_shreddit silently returned None for all elements
- Root cause: el.get_attribute("subreddit-prefixed-name", "") -- Playwright get_attribute() only
  accepts 1 argument; the second "" caused a TypeError silently caught by except Exception: return None
- Fix: el.get_attribute("subreddit-prefixed-name") or ""

### Bug 5 -- SQLite "duplicate column name: id"
- Root cause: post_cols included "id", but it was also hardcoded as PRIMARY KEY in CREATE TABLE
- Fix: Excluded "id" from post_cols list: [k for k in ... if k != "id"]

### Bug 6 -- Windows cp1252 UnicodeEncodeError
- Symptom: UnicodeEncodeError: charmap codec cant encode character (arrows, em-dashes, emoji)
- Fix: Replaced all Unicode box-drawing chars with ASCII equivalents in all print/tqdm.write calls

### Bug 7 -- Nested f-string quote issue (Python < 3.12)
- Symptom: SyntaxError: f-string: unmatched ( in SQLite insert statements
- Fix: Pre-computed column name strings outside f-strings using string concatenation

---

## Output Fields

### posts.json / posts.csv

| Field         | Description                            |
|---------------|----------------------------------------|
| id            | Reddit post ID (e.g. t3_abc123)        |
| title         | Post title                             |
| author        | Username                               |
| subreddit     | e.g. r/Python                          |
| score         | Upvote count                           |
| num_comments  | Comment count                          |
| permalink     | Full Reddit URL                        |
| domain        | Link domain or self.subreddit          |
| flair         | Post flair text                        |
| is_self       | True if text post                      |
| nsfw          | True if NSFW                           |
| is_video      | True if video post                     |
| created_utc   | ISO-8601 UTC timestamp                 |
| upvote_ratio  | Upvote ratio (if available)            |

### comments.json / comments.csv

| Field       | Description                            |
|-------------|----------------------------------------|
| id          | Comment ID                             |
| post_id     | Parent post ID                         |
| parent_id   | Parent comment/post ID                 |
| author      | Username                               |
| body        | Comment text                           |
| score       | Upvote count                           |
| depth       | Nesting depth (0 = top-level)          |
| created_utc | ISO-8601 UTC timestamp                 |

---

## Known Limitations

- Max ~27 posts loaded per page without scrolling (Reddit default)
- Scrolling loads more but Reddit caps feeds at ~1000 posts
- Comments via network interception may miss deeply nested threads
- Rate-limited by Reddit if too many requests (use --delay to slow down)
- Headless browser detection may vary -- use --show to debug

---

## Planned Improvements

- [ ] --schedule N -- run every N minutes, deduplicate by post id
- [ ] dashboard.html -- offline-capable web viewer for scraped posts
- [ ] test_scraper.py -- pytest suite for parser, output files, SQLite schema
- [ ] Better error messages for invalid subreddits
- [ ] Retry logic for network timeouts during scrolling
