"""Minimal test: exactly mirrors debug_reddit.py but uses the parse function."""
from playwright.sync_api import sync_playwright
import time

def parse_post_from_shreddit(el):
    try:
        post_id   = el.get_attribute("id") or el.get_attribute("name")
        permalink = el.get_attribute("permalink") or ""
        if not permalink.startswith("http"):
            permalink = "https://www.reddit.com" + permalink

        score_raw    = el.get_attribute("score") or "0"
        comment_raw  = el.get_attribute("comment-count") or "0"
        created_attr = el.get_attribute("created-timestamp")

        return {
            "id":           post_id,
            "title":        el.get_attribute("post-title"),
            "author":       el.get_attribute("author"),
            "subreddit":    el.get_attribute("subreddit-prefixed-name") or el.get_attribute("subreddit") or "",
            "score":        int(score_raw) if score_raw.lstrip("-").isdigit() else None,
            "num_comments": int(comment_raw) if comment_raw.isdigit() else None,
            "permalink":    permalink,
            "is_self":      el.get_attribute("post-type") == "self",
            "flair":        el.get_attribute("flair-text"),
            "domain":       el.get_attribute("domain"),
            "nsfw":         el.get_attribute("nsfw") == "true",
            "created_utc":  created_attr,
        }
    except Exception as e:
        print(f"  [parse error] {e}")
        return None

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    ctx = browser.new_context(
        user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
        viewport={'width': 1280, 'height': 900},
    )
    page = ctx.new_page()

    print("Loading page...")
    try:
        page.goto('https://www.reddit.com/r/python/hot/', wait_until='networkidle', timeout=30000)
        print("networkidle done")
    except Exception as e:
        print(f"goto exception: {e}")

    print(f"URL: {page.url}")

    els = page.query_selector_all('shreddit-post')
    print(f"Elements found: {len(els)}")

    posts = []
    for i, el in enumerate(els[:5]):
        post = parse_post_from_shreddit(el)
        print(f"  el[{i}]: post={post is not None}  id={post.get('id') if post else 'N/A'}  title={str(post.get('title'))[:40] if post else 'N/A'}")
        if post and post.get("id"):
            posts.append(post)

    print(f"\nParsed {len(posts)} valid posts from first 5 elements")
    if posts:
        print("SUCCESS - scraper should work")
    else:
        print("FAIL - all parses returned None or no id")
        # Raw attribute check
        if els:
            el = els[0]
            print("\nRaw attributes of first element:")
            for attr in ['id', 'post-title', 'author', 'score']:
                val = el.get_attribute(attr)
                print(f"  {attr} = {repr(val)}")

    browser.close()
