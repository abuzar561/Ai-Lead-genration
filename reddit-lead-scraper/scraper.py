"""
Reddit Scraper v3 - Playwright-based (no API key required)
Intercepts Reddit's internal network calls to capture post data cleanly.

Usage:
    python scraper.py <subreddit> [options]
    python scraper.py python worldnews programming  # multiple subreddits

Examples:
    python scraper.py python --limit 50 --sort hot
    python scraper.py worldnews --limit 100 --sort top --time week --comments
    python scraper.py programming --search "AI" --limit 25
    python scraper.py python datascience --limit 30 --format sqlite
"""

import argparse
import csv
import json
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus

from playwright.sync_api import sync_playwright, Response
from tqdm import tqdm

# ── Configuration ────────────────────────────────────────────────────────────

SCROLL_PAUSE   = 2.0   # seconds to wait between page scrolls
REQUEST_DELAY  = 1.5   # seconds between comment page loads
MAX_STALE      = 4     # consecutive no-new-post scrolls before giving up
HEADLESS       = True  # set False to watch the browser


# ── Field parsers ─────────────────────────────────────────────────────────────

def _ts(epoch_ms: float | None, *, ms: bool = True) -> str | None:
    """Convert epoch (ms or s) to ISO-8601 UTC string."""
    if not epoch_ms:
        return None
    try:
        ts = float(epoch_ms) / 1000 if ms else float(epoch_ms)
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    except Exception:
        return str(epoch_ms)


def parse_post_from_shreddit(el) -> dict | None:
    """Parse a post from the new <shreddit-post> custom element attributes."""
    try:
        post_id   = el.get_attribute("id") or el.get_attribute("name")
        permalink = el.get_attribute("permalink") or ""
        if not permalink.startswith("http"):
            permalink = "https://www.reddit.com" + permalink

        score_raw    = el.get_attribute("score") or "0"
        comment_raw  = el.get_attribute("comment-count") or "0"
        created_attr = el.get_attribute("created-timestamp")  # ISO string or ms
        ratio_raw    = el.get_attribute("upvote-ratio")       # e.g. "0.8"
        post_type    = (el.get_attribute("post-type") or "").lower()

        try:
            upvote_ratio = float(ratio_raw) if ratio_raw else None
        except ValueError:
            upvote_ratio = None

        return {
            "id":           post_id,
            "title":        el.get_attribute("post-title"),
            "author":       el.get_attribute("author"),
            "subreddit":    el.get_attribute("subreddit-prefixed-name") or
                            el.get_attribute("subreddit") or "",
            "score":        int(score_raw) if score_raw.lstrip("-").isdigit() else None,
            "upvote_ratio": upvote_ratio,   # read from DOM "upvote-ratio" attribute
            "num_comments": int(comment_raw) if comment_raw.isdigit() else None,
            "url":          el.get_attribute("content-href") or permalink,
            "permalink":    permalink,
            "selftext":     None,       # only available on post detail page
            "is_self":      post_type == "text",   # shreddit uses "text" for self posts
            "flair":        el.get_attribute("flair-text"),
            "domain":       el.get_attribute("domain"),
            "is_video":     el.get_attribute("is-video") == "true",
            "nsfw":         el.get_attribute("nsfw") == "true",
            "thumbnail":    el.get_attribute("thumbnail-url") or el.get_attribute("thumbnail"),
            "created_utc":  _ts(created_attr, ms=False)
                            if created_attr and created_attr.replace("-", "").replace(":", "").isdigit()
                            else created_attr,
            "_source":      "dom",
        }
    except Exception:
        return None


def parse_post_from_json(d: dict) -> dict:
    """Parse a post from Reddit's internal JSON/GraphQL payload."""
    # Handles both old-style (snake_case) and new-style (camelCase) field names.
    permalink = d.get("permalink") or d.get("url", "")
    if permalink and not permalink.startswith("http"):
        permalink = "https://www.reddit.com" + permalink

    created = d.get("created_utc") or (d.get("created", 0) / 1000 if d.get("created") else 0)

    return {
        "id":           d.get("id"),
        "title":        d.get("title"),
        "author":       d.get("author"),
        "subreddit":    d.get("subreddit") or d.get("subredditPrefixedName", ""),
        "score":        d.get("score"),
        "upvote_ratio": d.get("upvote_ratio") or d.get("upvoteRatio"),
        "num_comments": d.get("num_comments") or d.get("numComments"),
        "url":          d.get("url"),
        "permalink":    permalink,
        "selftext":     (d.get("selftext") or "").strip() or None,
        "is_self":      d.get("is_self") or d.get("isSelf"),
        "flair":        d.get("link_flair_text") or d.get("linkFlairText"),
        "domain":       d.get("domain"),
        "is_video":     d.get("is_video") or d.get("isVideo"),
        "nsfw":         d.get("over_18") or d.get("over18"),
        "thumbnail":    d.get("thumbnail"),
        "created_utc":  _ts(created, ms=False),
        "_source":      "network",
    }


def parse_comment(d: dict, post_id: str) -> dict:
    return {
        "id":          d.get("id"),
        "post_id":     post_id,
        "parent_id":   d.get("parent_id"),
        "author":      d.get("author"),
        "body":        (d.get("body") or "").strip(),
        "score":       d.get("score"),
        "depth":       d.get("depth", 0),
        "permalink":   "https://www.reddit.com" + d.get("permalink", "")
                       if d.get("permalink") else None,
        "created_utc": _ts(d.get("created_utc"), ms=False),
    }


def collect_comment_tree(listing: list, post_id: str) -> list[dict]:
    out = []
    for item in listing:
        if item.get("kind") != "t1":
            continue
        d = item.get("data", {})
        out.append(parse_comment(d, post_id))
        replies = d.get("replies")
        if isinstance(replies, dict):
            out.extend(collect_comment_tree(
                replies.get("data", {}).get("children", []), post_id
            ))
    return out


# ── Network response handlers ─────────────────────────────────────────────────

def _extract_network_posts(body, out: list) -> None:
    """Recursively find post objects inside any JSON response."""
    if isinstance(body, list):
        for item in body:
            _extract_network_posts(item, out)
    elif isinstance(body, dict):
        kind = body.get("kind")
        data = body.get("data") or {}
        # Old listing style: kind == "t3"
        if kind == "t3" and isinstance(data, dict) and data.get("title"):
            out.append(parse_post_from_json(data))
            return
        # New-style: dict contains 'title' and 'id' directly (GraphQL)
        if "title" in body and "id" in body and isinstance(body.get("score"), (int, float)):
            out.append(parse_post_from_json(body))
            return
        # Recurse into children / nested structures
        for v in body.values():
            if isinstance(v, (dict, list)):
                _extract_network_posts(v, out)


def _extract_network_comments(body, post_id: str, out: list) -> None:
    if isinstance(body, list):
        for item in body:
            _extract_network_comments(item, post_id, out)
    elif isinstance(body, dict):
        kind = body.get("kind")
        data = body.get("data") or {}
        if kind == "t1" and isinstance(data, dict) and data.get("body"):
            out.append(parse_comment(data, post_id))
        for v in data.values() if isinstance(data, dict) else []:
            if isinstance(v, (dict, list)):
                _extract_network_comments(v, post_id, out)
        replies = data.get("replies") if isinstance(data, dict) else None
        if isinstance(replies, dict):
            _extract_network_comments(replies, post_id, out)


# ── Core Playwright scraper ───────────────────────────────────────────────────

def _make_browser_ctx(pw, headless: bool = True):
    browser = pw.chromium.launch(headless=headless)
    ctx = browser.new_context(
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        viewport={"width": 1280, "height": 900},
        locale="en-US",
        java_script_enabled=True,
    )
    return browser, ctx


def _dismiss_popups(page) -> None:
    for sel in [
        "button[data-testid='NOTNOW_BUTTON']",
        "#login-required button",
        "button:has-text('Continue')",
        "button:has-text('Accept')",
        "div[role='dialog'] button:has-text('No')",
    ]:
        try:
            btn = page.query_selector(sel)
            if btn and btn.is_visible():
                btn.click()
                time.sleep(0.4)
        except Exception:
            pass


def scrape_posts(
    subreddit: str,
    sort: str = "hot",
    limit: int = 25,
    time_filter: str = "all",
    search_query: str | None = None,
    headless: bool = True,
) -> list[dict]:
    """Scrape posts from one subreddit. Each call owns its playwright context."""
    with sync_playwright() as pw:
        browser, ctx = _make_browser_ctx(pw, headless)
        page = ctx.new_page()

        # Build URL
        if search_query:
            url = (
                f"https://www.reddit.com/r/{subreddit}/search/"
                f"?q={quote_plus(search_query)}&restrict_sr=1&sort=relevance&t={time_filter}"
            )
        else:
            url = f"https://www.reddit.com/r/{subreddit}/{sort}/"
            if sort in ("top", "controversial"):
                url += f"?t={time_filter}"

        print(f"  -> {url}")
        try:
            page.goto(url, wait_until="networkidle", timeout=30_000)
        except Exception as e:
            print(f"  [warn] page load issue: {e} - continuing anyway")

        n_els = len(page.query_selector_all("shreddit-post"))
        if n_els == 0:
            print(f"  [warn] No elements found - subreddit may not exist")
            browser.close()
            return []

        _dismiss_popups(page)

        seen_ids: set[str] = set()
        all_posts: list[dict] = []
        stale = 0

        pbar = tqdm(total=limit, unit="post", desc=f"r/{subreddit}", ncols=70)

        while len(all_posts) < limit:
            els = page.query_selector_all("shreddit-post")
            for el in els:
                post = parse_post_from_shreddit(el)
                if not post:
                    continue
                pid = post.get("id")
                if pid and pid not in seen_ids:
                    seen_ids.add(pid)
                    all_posts.append(post)
                    pbar.update(1)

            if len(all_posts) >= limit:
                break

            prev = len(all_posts)
            page.evaluate("window.scrollBy(0, 3000)")

            try:
                page.wait_for_function(
                    f"document.querySelectorAll('shreddit-post').length > {len(seen_ids)}",
                    timeout=SCROLL_PAUSE * 1000,
                )
            except Exception:
                pass

            time.sleep(0.5)

            if len(all_posts) == prev:
                stale += 1
                if stale >= MAX_STALE:
                    pbar.write("  [info] No more posts loading - end of feed.")
                    break
            else:
                stale = 0

        pbar.close()
        browser.close()

    return all_posts[:limit]


def scrape_comments_for_post(post: dict, page) -> list[dict]:
    """Fetch comments for a single post by visiting its page and intercepting network."""
    post_id   = post.get("id", "")
    permalink = post.get("permalink", "")
    if not permalink:
        return []

    network_comments: list[dict] = []

    def _on_resp(resp: Response):
        url = resp.url
        if "reddit.com" not in url:
            return
        try:
            body = resp.json()
            _extract_network_comments(body, post_id, network_comments)
        except Exception:
            pass

    page.on("response", _on_resp)
    try:
        page.goto(permalink, wait_until="domcontentloaded", timeout=25_000)
        time.sleep(REQUEST_DELAY)
        _dismiss_popups(page)
        # Try clicking "load more comments" buttons
        for _ in range(3):
            more_btns = page.query_selector_all("button:has-text('more comment')")
            if not more_btns:
                break
            for btn in more_btns[:5]:
                try:
                    btn.click()
                    time.sleep(0.8)
                except Exception:
                    pass
    except Exception as e:
        print(f"    [warn] {e}")
    finally:
        page.remove_listener("response", _on_resp)

    # Deduplicate
    seen: set[str] = set()
    unique = []
    for c in network_comments:
        cid = c.get("id")
        if cid and cid not in seen:
            seen.add(cid)
            unique.append(c)
    return unique


def scrape_comments_for_posts(posts: list[dict], headless: bool = True) -> list[dict]:
    """Scrape comments for a batch of posts in a single browser session."""
    all_comments: list[dict] = []

    with sync_playwright() as pw:
        browser, ctx = _make_browser_ctx(pw, headless)
        page = ctx.new_page()

        pbar = tqdm(posts, unit="post", desc="Comments", ncols=70)
        for post in pbar:
            title = (post.get("title") or "")[:50]
            pbar.set_postfix_str(title, refresh=True)
            comments = scrape_comments_for_post(post, page)
            all_comments.extend(comments)
            pbar.write(f"    {len(comments)} comments <- {title}")

        pbar.close()
        browser.close()

    return all_comments


# -- Output helpers ------------------------------------------------------------

def save_json(data: list, path: Path) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tqdm.write(f"  [JSON]  -> {path}  ({len(data):,} records)")


def save_csv(data: list, path: Path) -> None:
    if not data:
        tqdm.write("  [skip] No data for CSV.")
        return
    keys = list(dict.fromkeys(k for row in data for k in row))
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(data)
    tqdm.write(f"  [CSV]   -> {path}  ({len(data):,} records)")


def save_sqlite(posts: list, comments: list, path: Path) -> None:
    con = sqlite3.connect(path)
    cur = con.cursor()

    post_cols = [k for k in dict.fromkeys(k for p in posts for k in p) if k != "id"] if posts else []
    if post_cols:
        col_defs  = ", ".join('"' + c + '" TEXT' for c in post_cols)
        col_names = ", ".join('"' + c + '"' for c in post_cols)
        cur.execute('CREATE TABLE IF NOT EXISTS posts (id TEXT PRIMARY KEY, ' + col_defs + ')')
        for p in posts:
            vals = [str(p.get(c, "")) if p.get(c) is not None else None for c in post_cols]
            placeholders = ", ".join(["?"] * (len(post_cols) + 1))
            cur.execute(
                'INSERT OR REPLACE INTO posts (id, ' + col_names + ') VALUES (' + placeholders + ')',
                [p.get("id")] + vals
            )

    comment_cols = [k for k in dict.fromkeys(k for c in comments for k in c) if k != "id"] if comments else []
    if comment_cols:
        col_defs  = ", ".join('"' + c + '" TEXT' for c in comment_cols)
        col_names = ", ".join('"' + c + '"' for c in comment_cols)
        cur.execute('CREATE TABLE IF NOT EXISTS comments (id TEXT PRIMARY KEY, ' + col_defs + ')')
        for c in comments:
            vals = [str(c.get(col, "")) if c.get(col) is not None else None for col in comment_cols]
            placeholders = ", ".join(["?"] * (len(comment_cols) + 1))
            cur.execute(
                'INSERT OR REPLACE INTO comments (id, ' + col_names + ') VALUES (' + placeholders + ')',
                [c.get("id")] + vals
            )

    con.commit()
    con.close()
    tqdm.write(f"  [SQLite]-> {path}  ({len(posts):,} posts, {len(comments):,} comments)")


def make_output_dir(label: str) -> Path:
    ts  = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = Path("output") / f"{label}_{ts}"
    out.mkdir(parents=True, exist_ok=True)
    return out


# -- CLI -----------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Reddit scraper v3 (Playwright) - no API key required",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("subreddits", nargs="+",
                   help="One or more subreddit names (without r/)")
    p.add_argument("--limit",    type=int, default=25,
                   help="Posts per subreddit (default: 25, max: 500)")
    p.add_argument("--sort",     choices=["hot", "new", "top", "rising", "controversial"],
                   default="hot")
    p.add_argument("--time",     choices=["hour", "day", "week", "month", "year", "all"],
                   default="all", dest="time_filter")
    p.add_argument("--search",   metavar="QUERY",
                   help="Search query (applied to all subreddits)")
    p.add_argument("--comments", action="store_true",
                   help="Also fetch comments for every post")
    p.add_argument("--format",   choices=["json", "csv", "sqlite", "both", "all"],
                   default="both",
                   help="Output format: json | csv | sqlite | both | all  (default: both json+csv)")
    p.add_argument("--show",     action="store_true",
                   help="Show browser window (not headless)")
    p.add_argument("--delay",    type=float, default=SCROLL_PAUSE,
                   help=f"Scroll pause in seconds (default: {SCROLL_PAUSE})")
    return p


def main() -> None:
    global HEADLESS, SCROLL_PAUSE
    args = build_parser().parse_args()
    if args.show:
        HEADLESS = False
    SCROLL_PAUSE = args.delay

    subs  = [s.strip().lstrip("r/") for s in args.subreddits]
    limit = max(1, min(args.limit, 500))
    label = "_".join(subs) if len(subs) <= 3 else f"{subs[0]}_and_{len(subs)-1}_more"
    out   = make_output_dir(label)
    fmt   = args.format

    print(f"\n{'='*62}")
    print(f"  Reddit Scraper v3  (Playwright, no auth)")
    print(f"  Subreddits : {', '.join('r/'+s for s in subs)}")
    print(f"  Mode       : {'search: ' + args.search if args.search else args.sort}")
    if args.sort in ("top", "controversial"):
        print(f"  Time filter: {args.time_filter}")
    print(f"  Limit      : {limit} posts/subreddit")
    print(f"  Comments   : {'yes' if args.comments else 'no'}")
    print(f"  Format     : {fmt}")
    print(f"  Output     : {out}/")
    print(f"{'='*62}\n")

    all_posts:    list[dict] = []
    all_comments: list[dict] = []

    for sub in subs:
        print(f"\n-- r/{sub} --")
        posts = scrape_posts(
            subreddit    = sub,
            sort         = args.sort,
            limit        = limit,
            time_filter  = args.time_filter,
            search_query = args.search,
            headless     = HEADLESS,
        )
        print(f"  Collected {len(posts):,} posts from r/{sub}")
        all_posts.extend(posts)

        if args.comments and posts:
            print(f"\n  Fetching comments for {len(posts)} posts in r/{sub} ...")
            comments = scrape_comments_for_posts(posts, headless=HEADLESS)
            all_comments.extend(comments)

    # -- Save outputs ---------------------------------------------------------
    print(f"\n{'-'*62}")
    print(f"  Total posts    : {len(all_posts):,}")
    print(f"  Total comments : {len(all_comments):,}")
    print(f"{'-'*62}")

    if fmt in ("json", "both", "all"):
        save_json(all_posts, out / "posts.json")
        if all_comments:
            save_json(all_comments, out / "comments.json")

    if fmt in ("csv", "both", "all"):
        save_csv(all_posts, out / "posts.csv")
        if all_comments:
            save_csv(all_comments, out / "comments.csv")

    if fmt in ("sqlite", "all"):
        save_sqlite(all_posts, all_comments, out / "reddit.db")

    print(f"\n[OK] Done! Output: {out.resolve()}\n")


if __name__ == "__main__":
    main()
