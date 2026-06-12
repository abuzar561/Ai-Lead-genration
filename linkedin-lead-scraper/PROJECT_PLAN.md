# 🔗 LinkedIn Lead Scraper — Project Plan

> **Status:** 📝 Planning only — no code written yet.
> **Goal:** Find potential clients on LinkedIn who need AI automation, websites, or web-development services — matching the rest of the AI Lead Generation Suite.

---

## 1. 📋 Project Overview

**What it does:** Scrape public LinkedIn signals (posts, people, and company activity) where someone expresses intent to hire for development/automation work, score each lead 0–100, and export clean data — consistent with the `facebook-lead-scraper` and `reddit-lead-scraper` modules.

**Primary outputs:**
- People/companies actively posting "looking for a developer", "need a website", "hiring for automation", etc.
- Decision-maker profiles (founders, marketing heads, ops managers at SMBs).
- Structured export (JSON / CSV) + optional SQLite store, ready to merge into the suite dashboard later.

---

## 2. ⚖️ IMPORTANT: Legal & Compliance (read first)

LinkedIn is **far stricter** than Facebook/Reddit. This must shape every technical decision.

- **LinkedIn User Agreement** prohibits scraping and automated access. Accounts that scrape get **restricted or permanently banned**.
- **Aggressive anti-bot**: behavioral detection, rate limits, CAPTCHAs, device fingerprinting, and the "you've been viewing too many profiles" wall.
- **Legal context:** *hiQ Labs v. LinkedIn* established that scraping **public** data is not automatically a CFAA violation — but it does **not** override LinkedIn's ToS (breach-of-contract risk remains) and does not cover **logged-in / private** data.
- **Privacy law:** GDPR / CCPA apply to personal data (names, job titles, contact info). Store the minimum, honor deletion requests, never resell.

**Practical rules we will follow:**
1. Only collect **public** data, ideally without login where possible.
2. **Throttle hard** — human-like delays, low daily volume, randomized timing.
3. Prefer a **dedicated throwaway account** (never the user's main account) if login is required.
4. Treat all collected data as PII; keep it local and private.
5. Document that this is for **authorized outreach/research only** (same disclaimer as the suite README).

---

## 3. 🧱 Approach Options (pick one in Phase 0)

LinkedIn can be approached four ways — ranked by realism for our use case:

| # | Approach | Pros | Cons | Recommendation |
|---|----------|------|------|----------------|
| **A** | **Official LinkedIn API** (Marketing/Sales Navigator/Partner) | Compliant, stable | Requires partner approval, expensive, almost no profile-search access for our use case | ❌ Not viable for lead-gen |
| **B** | **Browser automation w/ authenticated session** (Playwright + stealth) | Access to search & posts; mirrors our Reddit/Facebook pattern | Highest ban risk, needs login + careful throttling | ✅ **Primary** (with throwaway account) |
| **C** | **Google Dorking** (`site:linkedin.com/in "need a developer"`) | No LinkedIn login, lowest ban risk, **reuses our Facebook `google_dorker` logic** | Limited to indexed public snippets, no deep data | ✅ **Start here** (safest MVP) |
| **D** | **Third-party data APIs** (e.g. Proxycurl, Bright Data, Apify LinkedIn actors) | Compliant-ish, no infra, no ban risk to us | Paid per-request, ongoing cost | ⭐ **Best for scale/production** |

**Recommended path:** Build **Phase 1 on Approach C (Google Dorking)** — it's the safest, fastest MVP and reuses code we already have. Add **Approach B or D** later only if deeper data is needed.

---

## 4. 🛠️ Proposed Tech Stack

Kept consistent with the existing suite (Python + Flask + scoring + SQLite).

| Layer | Choice | Why |
|-------|--------|-----|
| Language | **Python 3.10+** | Same as rest of suite |
| Scraping (MVP / Approach C) | **requests + BeautifulSoup4 + lxml** | Parse Google dork results (reuse `google_dorker.py`) |
| Scraping (Approach B) | **Playwright (headless Chromium)** + `playwright-stealth` | Same engine as `reddit-lead-scraper`; better anti-detection than Selenium |
| 3rd-party option (Approach D) | **Proxycurl / Apify SDK** | Drop-in if we go the paid-API route |
| Anti-detection | `fake-useragent`, randomized delays, rotating proxies (optional) | Reduce blocks |
| Lead scoring | **Reuse `lead_scorer.py`** from facebook module | One scoring engine across the suite |
| Storage | **SQLite** (`sqlite3`) | Same as facebook module; easy to merge later |
| Config | `config.py` (keywords, weights, delays) | Mirror facebook module |
| Output | JSON / CSV exporter | Same as reddit module |
| (Later) UI/API | **Flask** | Fold into the shared dashboard |

**Likely `requirements.txt`:**
```
requests
beautifulsoup4
lxml
fake-useragent
python-dateutil
playwright          # only if Approach B
playwright-stealth  # only if Approach B
```

---

## 5. 🏗️ Planned Architecture

```
linkedin-lead-scraper/
├── PROJECT_PLAN.md            ← this file
├── README.md                  ← (later) usage docs
├── requirements.txt
├── config.py                  ← keywords, dork templates, scoring weights, delays
├── scraper.py                 ← main entry / CLI
├── scrapers/
│   ├── google_dork_linkedin.py  ← Approach C (MVP): site:linkedin.com dorks
│   └── playwright_linkedin.py   ← Approach B (later): authenticated session search
├── lead_scorer.py             ← (reuse/import from facebook module)
├── database.py                ← SQLite layer (leads table)
└── output/                    ← JSON/CSV exports (git-ignored)
```

---

## 6. 🎯 Target Data Fields

| Field | Source | Notes |
|-------|--------|-------|
| `full_name` | Profile / post author | PII |
| `headline` / `job_title` | Profile | Helps qualify decision-makers |
| `company` | Profile | SMB filter |
| `location` | Profile | Geo-targeting |
| `profile_url` | linkedin.com/in/... | Dedup key |
| `post_text` / `snippet` | Post or Google snippet | Intent signal |
| `post_url` | Activity URL | For outreach context |
| `keywords_matched` | Computed | Why it was flagged |
| `lead_score` | `lead_scorer.py` | 0–100 |
| `scraped_at` | Timestamp | Freshness |

---

## 7. 🔑 Intent Keywords (draft — reuse + extend suite keywords)

```
"looking for a web developer", "need a website", "hiring a developer",
"need AI automation", "looking for automation expert", "need a chatbot",
"seeking freelance developer", "need an app developed", "looking for an agency",
"need a landing page", "WordPress developer needed", "Shopify expert needed",
"need help automating", "looking for a SaaS developer"
```
Plus **urgency** ("urgent", "ASAP", "immediately") and **budget** ("budget", "paid", "$") signals — same scoring model as the Facebook module.

---

## 8. 🗺️ Build Phases (when we start)

| Phase | Scope | Deliverable |
|-------|-------|-------------|
| **0** | Decide approach (C first), set up folder, `config.py`, `requirements.txt` | Skeleton runs |
| **1 — MVP** | Google Dorking scraper (`site:linkedin.com/in` + keywords), parse snippets, dedup | List of public LinkedIn leads → JSON/CSV |
| **2 — Scoring** | Wire in `lead_scorer.py`, store in SQLite | Scored, persisted leads |
| **3 — Depth (optional)** | Approach B (Playwright + stealth + throwaway login) **or** Approach D (paid API) for richer profile data | Fuller profiles |
| **4 — Anti-detection** | Delays, UA rotation, optional proxies, CAPTCHA handling | Stable, low-ban scraping |
| **5 — Integration** | Flask endpoints + merge into suite dashboard | Unified lead dashboard |

---

## 9. ⚠️ Known Risks & Mitigations

| Risk | Mitigation |
|------|------------|
| Account ban (Approach B) | Throwaway account, low volume, human-like delays, stealth |
| IP block | Rotating residential proxies, request throttling |
| CAPTCHA walls | Back off, retry later, manual solve in `--show` mode |
| Sparse data via dorking | Accept as MVP; escalate to Approach B/D only if needed |
| Legal/ToS exposure | Public data only, document authorized use, respect privacy law |
| Google rate-limiting dorks | 2–5s randomized delays (same as facebook module) |

---

## 10. ✅ Decisions Needed From You (before coding)

1. **Which approach to build first?** → Recommended: **C (Google Dorking)** for a safe MVP.
2. **Is a paid 3rd-party API (Approach D) acceptable** if we need deeper data? (budget question)
3. **Target geography / industry filters?** (e.g. US SMBs, e-commerce, etc.)
4. **Throwaway LinkedIn account available** for Approach B if we go that route?

---

## 11. 📝 Change Log

| Date | Change |
|------|--------|
| 2026-06-08 | Project plan created. Folder scaffolded. No code yet — awaiting approach decision. |
