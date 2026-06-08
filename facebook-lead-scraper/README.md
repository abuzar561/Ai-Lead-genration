# 🎯 AI Lead Scraper

A multi-platform lead-generation tool that finds potential clients who are actively looking for **AI automation, websites, and web-application services**. It scrapes public posts, scores each lead 0–100 based on intent signals, and surfaces them in a premium dark-mode dashboard.

> ⚠️ For authorized lead-generation use only. Respect each platform's Terms of Service and rate limits.

---

## ✨ Features

- **Google Dorking scraper** — finds Facebook leads via Google search (`"need a website" site:facebook.com`) using Selenium + BeautifulSoup.
- **Lead scoring engine** — ranks leads 0–100 by keyword relevance, urgency, and budget signals.
- **SQLite storage** — leads, search configs, and scrape history persisted locally.
- **Flask API** — full CRUD over leads, keywords, scraping, stats, and CSV export.
- **Dashboard UI** — dark-mode/glassmorphism frontend served straight from Flask.
- **Configurable keywords** — all intent keywords and scoring weights live in `config.py`.

---

## 🏗️ Project Structure

```
ai-lead-scraper/
├── app.py                 # Flask API + serves the dashboard (port 5000)
├── config.py              # Keywords, scoring weights, scraper settings
├── database.py            # SQLite data layer
├── lead_scorer.py         # 0–100 lead scoring engine
├── test_scraper.py        # Standalone scraper test (visible browser)
├── requirements.txt       # Python dependencies
├── scrapers/
│   ├── __init__.py        # ScraperManager (orchestrator)
│   ├── google_dorker.py   # Facebook leads via Google dorking (Selenium)
│   └── reddit_scraper.py  # Reddit scraper
└── frontend/
    ├── index.html         # Dashboard UI
    ├── styles.css         # Styling
    └── app.js             # Frontend logic (talks to the API)
```

> Note: `leads.db`, `scraper.log`, `myenv/`, and `__pycache__/` are generated at runtime and are intentionally **not** tracked in git.

---

## 🚀 Getting Started

### 1. Prerequisites
- Python 3.10+
- Google Chrome (Selenium drives it; the driver is auto-managed by `webdriver-manager`)

### 2. Install

```bash
# Create & activate a virtual environment
python -m venv myenv
myenv\Scripts\activate        # Windows
# source myenv/bin/activate   # macOS/Linux

# Install dependencies
pip install -r requirements.txt
```

### 3. Run

```bash
python app.py
```

Then open the dashboard at **http://localhost:5000** (Flask serves both the API and the UI).

### 4. Standalone scraper test (visible browser)

```bash
python test_scraper.py
```

---

## ⚙️ Configuration

All settings live in `config.py`:

- `DEFAULT_KEYWORDS` — intent phrases to search for (e.g. *"need a website"*, *"AI automation"*).
- `URGENCY_KEYWORDS` / `BUDGET_KEYWORDS` — boost a lead's score.
- Scoring weights — how relevance, urgency, and budget combine into the 0–100 score.
- `GOOGLE_CONFIG["headless"]` — `True` runs Chrome hidden (default). Set to `False` to watch the scraper or solve a CAPTCHA manually.

---

## 📡 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/leads` | List leads (filterable) |
| GET | `/api/leads/<id>` | Single lead details |
| PUT | `/api/leads/<id>` | Update status/notes |
| DELETE | `/api/leads/<id>` | Delete a lead |
| POST | `/api/scrape` | Trigger a scrape |
| GET | `/api/scrape/status` | Current scrape progress |
| GET | `/api/stats` | Dashboard statistics |
| GET | `/api/keywords` | List keywords |
| POST | `/api/keywords` | Add keywords |
| DELETE | `/api/keywords/<id>` | Remove a keyword |
| GET | `/api/export` | Export leads as CSV |

---

## ⚠️ Known Limitations

- Google may rate-limit frequent dorking — keep 2–5 s delays between requests.
- Facebook posts may require login to view full content.
- Google snippets are short (~160 chars), so lead context can be limited.
- No official platform APIs are used, to stay within ToS.

---

## 📄 License

Private project — all rights reserved.
