# Reddit Scraper

A no-authentication Reddit scraper using **Playwright** (headless Chromium).
Intercepts Reddit's internal data calls for clean, structured output.

## Setup

```bash
pip install playwright
python -m playwright install chromium
```

## Usage

```bash
# Scrape 25 hot posts from r/python (default)
python scraper.py python

# Scrape 100 top posts from r/worldnews this week
python scraper.py worldnews --limit 100 --sort top --time week

# Also scrape all comments
python scraper.py python --limit 20 --comments

# Search for posts about "AI"
python scraper.py programming --search "AI" --limit 50

# Show the browser window while scraping
python scraper.py datascience --show

# Output as JSON only
python scraper.py MachineLearning --limit 50 --format json
```

## Arguments

| Argument | Default | Description |
|---|---|---|
| `subreddit` | required | Subreddit name (without `r/`) |
| `--limit` | 25 | Number of posts to fetch (max 500) |
| `--sort` | hot | Sort: `hot`, `new`, `top`, `rising`, `controversial` |
| `--time` | all | Time filter for top/controversial: `hour`, `day`, `week`, `month`, `year`, `all` |
| `--search` | — | Search query to filter posts |
| `--comments` | off | Also fetch all comments for each post |
| `--format` | both | Output format: `json`, `csv`, `both` |
| `--show` | off | Show the browser window (useful for debugging) |

## Output

Results are saved to `output/<subreddit>_<timestamp>/`:
- `posts.json` / `posts.csv`
- `comments.json` / `comments.csv` (if `--comments` is used)

## Post fields

`id`, `title`, `author`, `score`, `num_comments`, `permalink`, `domain`, `flair`, `created_utc`, `nsfw`, `is_video`, `url`, `selftext`, `upvote_ratio`, `thumbnail`

## Comment fields

`id`, `post_id`, `parent_id`, `author`, `body`, `score`, `depth`, `created_utc`
