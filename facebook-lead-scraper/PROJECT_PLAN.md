# 🎯 AI Lead Scraper — Project Plan

> **IMPORTANT:** Check this file before starting any work. Update it after every change.

---

## 📋 Project Overview

**Goal:** Build a multi-platform lead scraper to find potential clients who need AI automation, websites, and web application services.

**Approach:** Build ONE platform at a time. Get it working perfectly before moving to the next.

**Location:** `C:\Users\msn\ai-lead-scraper`

---

## 🏗️ Architecture

```
ai-lead-scraper/
├── PROJECT_PLAN.md          ← THIS FILE (check before any work)
├── app.py                   ← Flask API server (port 5000)
├── config.py                ← All configuration & keywords
├── database.py              ← SQLite database layer
├── lead_scorer.py           ← Lead scoring engine (0-100)
├── requirements.txt         ← Python dependencies
├── leads.db                 ← SQLite database (auto-created)
├── scraper.log              ← Log file
├── scrapers/
│   ├── __init__.py          ← ScraperManager (orchestrator)
│   └── google_dorker.py     ← Google dorking for Facebook leads (Selenium)
├── frontend/
│   ├── index.html           ← Dashboard UI
│   ├── styles.css           ← Styling
│   └── app.js               ← Frontend JavaScript
```

---

## 📊 Platform Progress

| # | Platform | Status | Notes |
|---|----------|--------|-------|
| 1 | **Facebook** (via Google Dorking) | ✅ COMPLETE | Selenium scraper, 20 leads verified, frontend done |
| 2 | Reddit / Twitter / Job Boards | ⬜ REMOVED | Stripped out — only Facebook is paid for. Re-add later when needed. |

---

## 🔧 Phase 1: Facebook Scraper (CURRENT)

### How it works
- Uses **Google Dorking** to search Facebook posts/groups via Google
- Queries like: `"need website" site:facebook.com`, `"AI automation" site:facebook.com`
- Parses Google results with BeautifulSoup
- Scores leads based on keyword relevance, urgency, budget signals
- Stores in SQLite database
- Displays in premium dashboard UI

### Checklist
- [x] Config file with keywords, scoring weights
- [x] SQLite database with leads, search_configs, scrape_history tables
- [x] Google dorker scraper (Facebook-focused dorks)
- [x] Lead scoring engine (0-100 with breakdown)
- [x] Flask API with CRUD endpoints
- [x] ScraperManager orchestrator
- [x] **Simplify ScraperManager** — Facebook only (removed reddit/twitter/job_board)
- [x] **Frontend styles.css** — Premium dark-mode dashboard
- [x] **Frontend app.js** — JavaScript to connect to API
- [x] **Backend tested** — API running on port 5000, all endpoints responding
- [x] **Frontend tested** — Dashboard served on port 8080
- [x] **requirements.txt fixed** — Added selenium + webdriver-manager
- [x] **test_scraper.py created** — Standalone test (no Flask/frontend, headless=False)
- [x] **Test full scrape flow** — 20 real Facebook leads found! Chrome visible, scraper working
- [x] **Fix Unicode bug** — _clean() helper strips private-use chars that broke Windows console
- [ ] **Build frontend** — Premium dark-mode dashboard (next step)

### API Endpoints (Phase 1)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/leads` | List leads (filterable) |
| GET | `/api/leads/<id>` | Single lead details |
| PUT | `/api/leads/<id>` | Update status/notes |
| DELETE | `/api/leads/<id>` | Delete a lead |
| POST | `/api/scrape` | Trigger Facebook scrape |
| GET | `/api/scrape/status` | Current scrape progress |
| GET | `/api/stats` | Dashboard statistics |
| GET | `/api/keywords` | List keywords |
| POST | `/api/keywords` | Add keywords |
| DELETE | `/api/keywords/<id>` | Remove keyword |
| GET | `/api/export` | Export leads as CSV |

### Default Keywords
```
AI automation, website developer, build website, chatbot, web application,
automate business, need developer, landing page, e-commerce, freelancer,
AI integration, custom software
```

---

## 🎨 Frontend Design
- **Theme:** Dark mode with glassmorphism
- **Colors:** Purple/violet primary (#6C5CE7), dark backgrounds (#0a0a1a)
- **Font:** Inter (Google Fonts)
- **Pages:** Dashboard, Leads, Scraper Control, Keywords, Settings

---

## ⚠️ Known Limitations
- Google may rate-limit or block frequent dorking — use 2-5s delays
- Facebook posts may require login to view full content
- Snippets from Google are limited (160 chars)
- No direct Facebook API used (TOS compliance)

---

## 📝 Change Log

| Date | Change | Details |
|------|--------|---------|
| 2026-06-05 | Project created | Initial backend (config, database, scorer, Flask API, Google dorker) |
| 2026-06-05 | Refocused to Facebook only | Removed other platform scrapers, simplified ScraperManager |
| 2026-06-05 | Frontend started | index.html created, working on styles.css and app.js |
| 2026-06-05 | Selenium scraper ready | headless=False, requirements.txt fixed, test_scraper.py added |
| 2026-06-05 | Scraper VERIFIED WORKING | 20 real Facebook leads found in one run, Unicode fix applied |
| 2026-06-05 | Frontend complete | Premium dark-mode dashboard, scraping overlay, API health indicator |
| 2026-06-08 | Cleaned to Facebook-only | Removed reddit_scraper.py, save_reddit_leads.py, test_reddit_scraper.py; trimmed config (Reddit/Twitter/JobBoard); fixed elapsed-time bug in test_scraper.py |

---

## 🚀 How to Run

```bash
# 1. Install dependencies (first time only)
cd C:\Users\msn\ai-lead-scraper
myenv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Start everything (Flask serves BOTH the API and the dashboard)
myenv\Scripts\python.exe app.py

# 3. Open the dashboard in your browser
#    http://localhost:5000
```

**Headless mode:** the scraper now runs Chrome **hidden** by default
(`GOOGLE_CONFIG["headless"] = True` in `config.py`). No browser window pops
up when you click "Start Scraping" in the dashboard. Set it to `False` if you
ever need to watch it / solve a Google CAPTCHA manually.

**Standalone scraper test (visible browser):** `myenv\Scripts\python.exe test_scraper.py`

---

## 📌 Next Steps (after Facebook is done)
1. Test Facebook scraper thoroughly
2. Add Reddit scraper (Phase 2)
3. Add Twitter/X scraper (Phase 3)
4. Add Job Board scraper (Phase 4)
5. Add scheduled/automated scraping
6. Add email notifications for hot leads
