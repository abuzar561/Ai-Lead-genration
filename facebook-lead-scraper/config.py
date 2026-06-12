"""
Configuration for the AI Lead Scraper application.
All settings are centralized here for easy modification.
"""

import os

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except Exception:  # pragma: no cover - dotenv optional
    pass

# =============================================================================
# Database
# =============================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(BASE_DIR, "leads.db")  # legacy SQLite (fallback only)

# Supabase Postgres connection (credentials come from .env — never commit them).
SUPABASE_DB = {
    "host":     os.environ.get("SUPABASE_DB_HOST", ""),
    "port":     int(os.environ.get("SUPABASE_DB_PORT", "5432")),
    "user":     os.environ.get("SUPABASE_DB_USER", ""),
    "password": os.environ.get("SUPABASE_DB_PASSWORD", ""),
    "dbname":   os.environ.get("SUPABASE_DB_NAME", "postgres"),
    "sslmode":  os.environ.get("SUPABASE_DB_SSLMODE", "require"),
}

# True when Supabase creds are present → app uses Postgres instead of SQLite.
USE_SUPABASE = bool(SUPABASE_DB["host"] and SUPABASE_DB["password"])

# =============================================================================
# Default Keywords — what signals that someone needs our services
# =============================================================================
DEFAULT_KEYWORDS = [
    # AI / Automation
    "need AI automation",
    "looking for AI solution",
    "AI chatbot for my business",
    "automate my business",
    "need a chatbot",
    "looking for automation",
    "AI for small business",
    "machine learning solution",
    "need AI developer",
    # Web Development
    "need a website",
    "looking for web developer",
    "build me a website",
    "need web application",
    "looking for developer",
    "build me an app",
    "website for my business",
    "need an e-commerce site",
    "redesign my website",
    "need a landing page",
    # General
    "looking for freelancer",
    "need a programmer",
    "hire a developer",
    "software development",
]

# =============================================================================
# Urgency Keywords — boost lead score when these appear
# =============================================================================
URGENCY_KEYWORDS = [
    "asap",
    "urgent",
    "immediately",
    "need today",
    "right now",
    "as soon as possible",
    "deadline",
    "rush",
    "time sensitive",
    "this week",
]

# =============================================================================
# Budget Keywords — positive signals about willingness to pay
# =============================================================================
BUDGET_KEYWORDS = [
    "budget",
    "willing to pay",
    "my budget is",
    "can pay",
    "price range",
    "how much",
    "quote",
    "estimate",
    "rate",
    "compensation",
    "paid",
    "paying",
    "$",
]

# =============================================================================
# Platforms
# =============================================================================
PLATFORMS = [
    "facebook",  # Facebook via Google Dorking
    "reddit",    # Reddit lead subreddits via Playwright
]

# =============================================================================
# Google Dorking Configuration
# =============================================================================
GOOGLE_CONFIG = {
    "results_per_query": 10,
    "delay_min": 2.0,   # Minimum seconds between requests
    "delay_max": 5.0,   # Maximum seconds between requests
    "headless": True,   # True = Chrome runs hidden (no window). Set False to watch it.
    "max_queries": 5,   # How many Google searches per scrape run
}

# =============================================================================
# Lead Scoring Weights (must sum to 100)
# =============================================================================
SCORING_WEIGHTS = {
    "keyword_relevance": 30,   # How many target keywords appear
    "urgency": 20,             # Urgency indicators found
    "budget_signals": 15,      # Budget / payment mentions
    "platform_quality": 15,    # Direct request vs. general post
    "recency": 10,             # How recent the post is
    "engagement": 10,          # Upvotes, likes, comments
}

PLATFORM_QUALITY_SCORES = {
    "facebook":     60,
    "reddit":       70,   # lead subreddits (forhire/hiring) are high-intent
    "linkedin":     65,
    "web":          50,
    "google":       50,
    "default":      40,
}

# =============================================================================
# Rate Limiting
# =============================================================================
RATE_LIMIT = {
    "requests_per_minute": 10,
    "delay_between_requests": 3,   # seconds
    "backoff_multiplier": 2,       # exponential backoff on errors
    "max_retries": 3,
}

# =============================================================================
# Flask
# =============================================================================
FLASK_CONFIG = {
    "host": "0.0.0.0",
    "port": 5000,
    "debug": True,
}

# =============================================================================
# Logging
# =============================================================================
LOG_LEVEL = "INFO"
LOG_FILE = os.path.join(BASE_DIR, "scraper.log")
