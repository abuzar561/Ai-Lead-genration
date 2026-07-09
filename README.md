<div align="center">

# 🎯 AI Lead Generation Suite
<img width="1911" height="936" alt="Screenshot 2026-07-02 161713" src="https://github.com/user-attachments/assets/e6899708-aaa5-47e2-be79-a6e2a62888e5" />

**A multi-platform toolkit for discovering high-intent business leads — people actively looking for AI automation, websites, and web-development services.**

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)
![Selenium](https://img.shields.io/badge/Selenium-Facebook-43B02A?logo=selenium&logoColor=white)
![Playwright](https://img.shields.io/badge/Playwright-Reddit-2EAD33?logo=playwright&logoColor=white)
![License](https://img.shields.io/badge/License-Proprietary-red)
![Status](https://img.shields.io/badge/Status-Active-success)

</div>

---

## 📖 Overview

This repository bundles two complementary lead-generation scrapers under one roof. Each finds public posts where someone signals they need development or automation work, so you can reach out before your competitors do.

| Module | Platform | Engine | What it does |
|--------|----------|--------|--------------|
| [**Facebook Lead Scraper**](./facebook-lead-scraper) | Facebook (via Google Dorking) | Selenium + BeautifulSoup | Finds Facebook posts/groups via Google, scores each lead 0–100, and serves a dashboard + REST API |
| [**Reddit Lead Scraper**](./reddit-lead-scraper) | Reddit | Playwright (headless) | No-auth Reddit scraper that intercepts internal data calls for clean, structured post/comment exports |

---

## 🗂️ Repository Structure

```
Ai-Lead-genration/
├── facebook-lead-scraper/     # Flask app + Selenium Google-dork scraper + scoring + dashboard
│   ├── app.py                 # Flask API & dashboard server (port 5000)
│   ├── config.py              # Keywords, scoring weights, scraper settings
│   ├── database.py            # SQLite data layer
│   ├── lead_scorer.py         # 0–100 lead scoring engine
│   ├── scrapers/              # ScraperManager + Google dorker + Reddit scraper
│   ├── frontend/              # Dark-mode dashboard (HTML/CSS/JS)
│   └── requirements.txt
│
├── reddit-lead-scraper/       # Standalone Playwright Reddit scraper (CLI)
│   ├── scraper.py             # Main CLI scraper
│   ├── lead_scraper.py        # Lead-focused scraping logic
│   └── requirements.txt
│
├── .gitignore
├── LICENSE
└── README.md                  # You are here
```

---

## 🚀 Quick Start

Each module is self-contained with its own dependencies. Pick the one you need:

### Facebook Lead Scraper
```bash
cd facebook-lead-scraper
python -m venv myenv && myenv\Scripts\activate     # Windows
pip install -r requirements.txt
python app.py                                      # → http://localhost:5000
```
See **[facebook-lead-scraper/README.md](./facebook-lead-scraper/README.md)** for the full API reference and configuration.

### Reddit Lead Scraper
```bash
cd reddit-lead-scraper
pip install -r requirements.txt
python -m playwright install chromium
python scraper.py python --limit 50 --sort top --time week
```
See **[reddit-lead-scraper/README.md](./reddit-lead-scraper/README.md)** for all CLI options and output fields.

---

## ✨ Highlights

- **Intent-based discovery** — searches tuned keywords (*"need a website"*, *"AI automation"*, *"looking for developer"*).
- **Lead scoring** — the Facebook module ranks each lead 0–100 by relevance, urgency, and budget signals.
- **Clean exports** — JSON / CSV output and a SQLite store, ready for your CRM.
- **No paid APIs** — both scrapers work off public data to stay within platform Terms of Service.
- **Dashboard UI** — manage, filter, and export Facebook leads from a polished dark-mode interface.

---

## ⚠️ Disclaimer

These tools are intended for **legitimate, authorized lead-generation and research** only. You are responsible for complying with the Terms of Service of each platform, applicable rate limits, and data-protection / privacy laws (e.g. GDPR, CAN-SPAM) in your jurisdiction. Use respectful request delays and do not scrape private or login-gated content.

---

## 📄 License

Proprietary — All Rights Reserved. See [LICENSE](./LICENSE).
