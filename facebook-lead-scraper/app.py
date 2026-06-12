"""
Flask API server for the AI Lead Scraper.

Endpoints
---------
Leads:
  GET    /api/leads          — list leads (filterable)
  GET    /api/leads/<id>     — single lead
  PUT    /api/leads/<id>     — update lead status / notes
  DELETE /api/leads/<id>     — delete a lead

Scraping:
  POST   /api/scrape         — trigger a new scrape
  GET    /api/scrape/status  — current scrape progress

Dashboard:
  GET    /api/stats          — aggregate dashboard stats

Keywords:
  GET    /api/keywords       — list saved keyword configs
  POST   /api/keywords       — add a keyword config
  DELETE /api/keywords/<id>  — remove a keyword config

Export:
  GET    /api/export         — download leads as CSV
"""

import csv
import io
import json
import logging
import sys
import os

from flask import Flask, jsonify, request, Response
from flask_cors import CORS

# ── project imports ──────────────────────────────────────────────────────────
from config import DEFAULT_KEYWORDS, FLASK_CONFIG, LOG_FILE, LOG_LEVEL, PLATFORMS
from database import (
    init_db,
    insert_lead,
    bulk_insert_leads,
    get_lead,
    get_leads,
    count_leads,
    update_lead,
    delete_lead,
    get_stats,
    add_search_config,
    get_search_configs,
    delete_search_config,
    log_scrape,
)
from lead_scorer import score_and_enrich
from scrapers import ScraperManager

# ── logging setup ────────────────────────────────────────────────────────────

# Windows consoles default to cp1252, which can't encode the ✓/═ chars used in
# some log messages. Force UTF-8 so scrape logging doesn't raise UnicodeEncodeError.
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)

# ── Flask app ────────────────────────────────────────────────────────────────

FRONTEND_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend")

app = Flask(__name__, static_folder=FRONTEND_DIR, static_url_path="")
CORS(app)  # allow all origins (so the dashboard also works if opened separately)

scraper_manager = ScraperManager()


# ── error helpers ────────────────────────────────────────────────────────────

def _error(message: str, status: int = 400):
    return jsonify({"error": message}), status


def _ok(data=None, message: str = "success"):
    payload = {"status": "ok", "message": message}
    if data is not None:
        payload["data"] = data
    return jsonify(payload)


# ═════════════════════════════════════════════════════════════════════════════
# Leads
# ═════════════════════════════════════════════════════════════════════════════

@app.route("/api/leads", methods=["GET"])
def api_get_leads():
    """List leads with optional filters and pagination."""
    try:
        platform = request.args.get("platform")
        status = request.args.get("status")
        keyword = request.args.get("keyword")
        min_score = request.args.get("min_score", type=int)
        sort_by = request.args.get("sort_by", "score")
        sort_order = request.args.get("sort_order", "DESC")
        limit = request.args.get("limit", 100, type=int)
        offset = request.args.get("offset", 0, type=int)

        leads = get_leads(
            platform=platform,
            status=status,
            min_score=min_score,
            keyword=keyword,
            sort_by=sort_by,
            sort_order=sort_order,
            limit=limit,
            offset=offset,
        )
        total = count_leads(
            platform=platform,
            status=status,
            min_score=min_score,
            keyword=keyword,
        )

        return jsonify({
            "status": "ok",
            "data": leads,
            "total": total,
            "limit": limit,
            "offset": offset,
        })
    except Exception as exc:
        logger.exception("Error fetching leads")
        return _error(str(exc), 500)


@app.route("/api/leads/<int:lead_id>", methods=["GET"])
def api_get_lead(lead_id: int):
    lead = get_lead(lead_id)
    if not lead:
        return _error("Lead not found", 404)
    return _ok(lead)


@app.route("/api/leads/<int:lead_id>", methods=["PUT"])
def api_update_lead(lead_id: int):
    body = request.get_json(silent=True) or {}
    updated = update_lead(lead_id, body)
    if not updated:
        return _error("Lead not found", 404)
    return _ok(updated, "Lead updated")


@app.route("/api/leads/<int:lead_id>", methods=["DELETE"])
def api_delete_lead(lead_id: int):
    if delete_lead(lead_id):
        return _ok(message="Lead deleted")
    return _error("Lead not found", 404)


# ═════════════════════════════════════════════════════════════════════════════
# Scraping
# ═════════════════════════════════════════════════════════════════════════════

@app.route("/api/scrape", methods=["POST"])
def api_trigger_scrape():
    """
    Trigger a scrape run.

    Body (all optional)::

        {
            "keywords": ["need a website", "AI automation"],
            "platforms": ["facebook"]
        }
    """
    if scraper_manager.status["running"]:
        return _error("A scrape is already running", 409)

    body = request.get_json(silent=True) or {}
    # Per-platform keywords, e.g. {"facebook": [...], "reddit": [...]}.
    keywords_by_platform = body.get("keywords_by_platform") or {}
    # Legacy / fallback single list applied to any platform without its own.
    keywords = body.get("keywords") or DEFAULT_KEYWORDS
    platforms = body.get("platforms") or PLATFORMS

    # Validate platforms
    valid = set(ScraperManager.SCRAPERS.keys())
    platforms = [p for p in platforms if p in valid]
    if not platforms:
        return _error(f"No valid platforms. Choose from: {sorted(valid)}")

    def _kw_for(plat):
        """Resolve the keyword list for a platform (its own, else the fallback)."""
        kw = keywords_by_platform.get(plat)
        return kw if kw else keywords

    def _on_complete(leads):
        """Callback: score leads (per-platform keywords) and insert into DB."""
        for lead in leads:
            score_and_enrich(lead, custom_keywords=_kw_for(lead.get("platform")))
            insert_lead(lead)
        # Log the scrape
        for plat in platforms:
            plat_leads = [l for l in leads if l.get("platform") == plat]
            log_scrape(plat, json.dumps(_kw_for(plat)[:3]), len(plat_leads))
        logger.info("Scrape callback: %d leads scored & saved", len(leads))

    scraper_manager.run_all_async(
        keywords=keywords,
        platforms=platforms,
        keywords_by_platform=keywords_by_platform,
        callback=_on_complete,
    )

    return jsonify({
        "status": "ok",
        "message": "Scrape started",
        "keywords": keywords[:10],  # truncate for response
        "keywords_by_platform": {p: _kw_for(p)[:10] for p in platforms},
        "platforms": platforms,
    }), 202


@app.route("/api/scrape/status", methods=["GET"])
def api_scrape_status():
    return jsonify({"status": "ok", "data": scraper_manager.status})


# ═════════════════════════════════════════════════════════════════════════════
# Dashboard Stats
# ═════════════════════════════════════════════════════════════════════════════

@app.route("/api/stats", methods=["GET"])
def api_stats():
    try:
        stats = get_stats()
        return _ok(stats)
    except Exception as exc:
        logger.exception("Error fetching stats")
        return _error(str(exc), 500)


# ═════════════════════════════════════════════════════════════════════════════
# Keywords / Search Configs
# ═════════════════════════════════════════════════════════════════════════════

@app.route("/api/keywords", methods=["GET"])
def api_get_keywords():
    configs = get_search_configs()
    return _ok({
        "configs": configs,
        "default_keywords": DEFAULT_KEYWORDS,
    })


@app.route("/api/keywords", methods=["POST"])
def api_add_keywords():
    body = request.get_json(silent=True) or {}
    keywords = body.get("keywords", [])
    platforms = body.get("platforms", PLATFORMS)

    if not keywords:
        return _error("keywords list is required")

    config_id = add_search_config(
        json.dumps(keywords),
        json.dumps(platforms),
    )
    return jsonify({
        "status": "ok",
        "message": "Keyword config saved",
        "id": config_id,
    }), 201


@app.route("/api/keywords/<int:config_id>", methods=["DELETE"])
def api_delete_keywords(config_id: int):
    if delete_search_config(config_id):
        return _ok(message="Keyword config deleted")
    return _error("Config not found", 404)


# ═════════════════════════════════════════════════════════════════════════════
# CSV Export
# ═════════════════════════════════════════════════════════════════════════════

@app.route("/api/export", methods=["GET"])
def api_export_csv():
    """Export all (or filtered) leads as a downloadable CSV file."""
    try:
        platform = request.args.get("platform")
        status = request.args.get("status")
        min_score = request.args.get("min_score", type=int)

        leads = get_leads(
            platform=platform,
            status=status,
            min_score=min_score,
            limit=10000,
        )

        output = io.StringIO()
        writer = csv.writer(output)
        # Header
        writer.writerow([
            "ID", "Name", "Platform", "Score", "Status",
            "Source URL", "Content", "Keywords Matched",
            "Email", "Phone", "Created At", "Notes",
        ])
        for lead in leads:
            writer.writerow([
                lead.get("id"),
                lead.get("name"),
                lead.get("platform"),
                lead.get("score"),
                lead.get("status"),
                lead.get("source_url"),
                lead.get("content", "")[:500],
                lead.get("keywords_matched"),
                lead.get("email"),
                lead.get("phone"),
                lead.get("created_at"),
                lead.get("notes"),
            ])

        csv_data = output.getvalue()
        return Response(
            csv_data,
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=leads_export.csv"},
        )
    except Exception as exc:
        logger.exception("CSV export error")
        return _error(str(exc), 500)


# ═════════════════════════════════════════════════════════════════════════════
# Health
# ═════════════════════════════════════════════════════════════════════════════

@app.route("/api/health", methods=["GET"])
def api_health():
    return jsonify({"status": "ok", "message": "AI Lead Scraper API is running"})


@app.route("/", methods=["GET"])
def index():
    """Serve the dashboard frontend."""
    return app.send_static_file("index.html")


@app.route("/api", methods=["GET"])
def api_info():
    return jsonify({
        "name": "AI Lead Scraper API",
        "version": "1.0.0",
        "endpoints": {
            "leads": "/api/leads",
            "scrape": "/api/scrape",
            "stats": "/api/stats",
            "keywords": "/api/keywords",
            "export": "/api/export",
            "health": "/api/health",
        },
    })


# ═════════════════════════════════════════════════════════════════════════════
# Main
# ═════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    init_db()
    port = FLASK_CONFIG["port"]
    logger.info("Starting AI Lead Scraper on port %d", port)
    print("\n" + "=" * 60)
    print("  AI LEAD SCRAPER is running!")
    print(f"  Open the dashboard:  http://localhost:{port}")
    print("=" * 60 + "\n")
    app.run(
        host=FLASK_CONFIG["host"],
        port=port,
        debug=FLASK_CONFIG["debug"],
        use_reloader=False,  # avoid a 2nd process launching Chrome twice during scrapes
    )
