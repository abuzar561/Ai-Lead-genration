"""
SQLite database layer for the AI Lead Scraper.

Tables
------
- leads            : scraped leads with scoring and status tracking
- search_configs   : saved keyword / platform configurations
- scrape_history   : audit log of every scrape run
"""

import sqlite3
import logging
from datetime import datetime
from typing import Any

from config import DATABASE_PATH

logger = logging.getLogger(__name__)


# ── helpers ──────────────────────────────────────────────────────────────────

def get_connection() -> sqlite3.Connection:
    """Return a new connection with row‑factory enabled."""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def dict_from_row(row: sqlite3.Row | None) -> dict | None:
    """Convert a sqlite3.Row to a plain dict (JSON‑serialisable)."""
    if row is None:
        return None
    return dict(row)


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict]:
    return [dict(r) for r in rows]


# ── schema ───────────────────────────────────────────────────────────────────

def init_db() -> None:
    """Create all tables if they don't exist yet."""
    conn = get_connection()
    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS leads (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                name            TEXT    NOT NULL DEFAULT '',
                platform        TEXT    NOT NULL DEFAULT '',
                source_url      TEXT    NOT NULL DEFAULT '',
                content         TEXT    NOT NULL DEFAULT '',
                keywords_matched TEXT   NOT NULL DEFAULT '[]',
                score           INTEGER NOT NULL DEFAULT 0,
                score_breakdown TEXT    NOT NULL DEFAULT '{}',
                email           TEXT    NOT NULL DEFAULT '',
                phone           TEXT    NOT NULL DEFAULT '',
                status          TEXT    NOT NULL DEFAULT 'new'
                                    CHECK(status IN ('new','contacted','converted','archived')),
                created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
                notes           TEXT    NOT NULL DEFAULT ''
            );

            CREATE INDEX IF NOT EXISTS idx_leads_platform ON leads(platform);
            CREATE INDEX IF NOT EXISTS idx_leads_score    ON leads(score DESC);
            CREATE INDEX IF NOT EXISTS idx_leads_status   ON leads(status);

            CREATE TABLE IF NOT EXISTS search_configs (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                keywords    TEXT    NOT NULL DEFAULT '[]',
                platforms   TEXT    NOT NULL DEFAULT '[]',
                active      INTEGER NOT NULL DEFAULT 1,
                created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS scrape_history (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                platform        TEXT    NOT NULL DEFAULT '',
                query           TEXT    NOT NULL DEFAULT '',
                results_count   INTEGER NOT NULL DEFAULT 0,
                timestamp       TEXT    NOT NULL DEFAULT (datetime('now'))
            );
        """)
        conn.commit()
        logger.info("Database initialised at %s", DATABASE_PATH)
    finally:
        conn.close()


# ── leads CRUD ───────────────────────────────────────────────────────────────

def insert_lead(lead: dict[str, Any]) -> int | None:
    """
    Insert a lead if it doesn't already exist (deduplicated by source_url).
    Returns the new row id, or None if a duplicate was skipped.
    """
    conn = get_connection()
    try:
        # ── dedup check ──
        existing = conn.execute(
            "SELECT id FROM leads WHERE source_url = ?",
            (lead.get("source_url", ""),),
        ).fetchone()
        if existing:
            logger.debug("Duplicate lead skipped: %s", lead.get("source_url"))
            return None

        cur = conn.execute(
            """INSERT INTO leads
               (name, platform, source_url, content, keywords_matched,
                score, score_breakdown, email, phone, status, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                lead.get("name", ""),
                lead.get("platform", ""),
                lead.get("source_url", ""),
                lead.get("content", ""),
                lead.get("keywords_matched", "[]"),
                lead.get("score", 0),
                lead.get("score_breakdown", "{}"),
                lead.get("email", ""),
                lead.get("phone", ""),
                lead.get("status", "new"),
                lead.get("notes", ""),
            ),
        )
        conn.commit()
        logger.info("Inserted lead #%s — %s", cur.lastrowid, lead.get("name", ""))
        return cur.lastrowid
    finally:
        conn.close()


def bulk_insert_leads(leads: list[dict[str, Any]]) -> dict:
    """Insert many leads, deduplicating. Returns summary stats."""
    inserted, skipped = 0, 0
    for lead in leads:
        result = insert_lead(lead)
        if result is not None:
            inserted += 1
        else:
            skipped += 1
    return {"inserted": inserted, "skipped_duplicates": skipped, "total": len(leads)}


def get_lead(lead_id: int) -> dict | None:
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        return dict_from_row(row)
    finally:
        conn.close()


def get_leads(
    platform: str | None = None,
    status: str | None = None,
    min_score: int | None = None,
    keyword: str | None = None,
    sort_by: str = "score",
    sort_order: str = "DESC",
    limit: int = 100,
    offset: int = 0,
) -> list[dict]:
    """Fetch leads with optional filtering, sorting, and pagination."""
    conn = get_connection()
    try:
        clauses: list[str] = []
        params: list[Any] = []

        if platform:
            clauses.append("platform = ?")
            params.append(platform)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if min_score is not None:
            clauses.append("score >= ?")
            params.append(min_score)
        if keyword:
            clauses.append("(content LIKE ? OR name LIKE ? OR keywords_matched LIKE ?)")
            kw = f"%{keyword}%"
            params.extend([kw, kw, kw])

        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""

        # Whitelist sortable columns
        allowed_sort = {"score", "created_at", "platform", "status", "name"}
        if sort_by not in allowed_sort:
            sort_by = "score"
        if sort_order.upper() not in ("ASC", "DESC"):
            sort_order = "DESC"

        query = f"""
            SELECT * FROM leads {where}
            ORDER BY {sort_by} {sort_order}
            LIMIT ? OFFSET ?
        """
        params.extend([limit, offset])

        rows = conn.execute(query, params).fetchall()
        return rows_to_dicts(rows)
    finally:
        conn.close()


def count_leads(
    platform: str | None = None,
    status: str | None = None,
    min_score: int | None = None,
    keyword: str | None = None,
) -> int:
    conn = get_connection()
    try:
        clauses: list[str] = []
        params: list[Any] = []
        if platform:
            clauses.append("platform = ?")
            params.append(platform)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if min_score is not None:
            clauses.append("score >= ?")
            params.append(min_score)
        if keyword:
            clauses.append("(content LIKE ? OR name LIKE ? OR keywords_matched LIKE ?)")
            kw = f"%{keyword}%"
            params.extend([kw, kw, kw])
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        row = conn.execute(f"SELECT COUNT(*) as cnt FROM leads {where}", params).fetchone()
        return row["cnt"]
    finally:
        conn.close()


def update_lead(lead_id: int, updates: dict[str, Any]) -> dict | None:
    """Update mutable fields on a lead."""
    conn = get_connection()
    try:
        allowed = {"status", "notes", "email", "phone", "score", "name"}
        fields = {k: v for k, v in updates.items() if k in allowed}
        if not fields:
            return get_lead(lead_id)

        set_clause = ", ".join(f"{k} = ?" for k in fields)
        values = list(fields.values()) + [lead_id]
        conn.execute(f"UPDATE leads SET {set_clause} WHERE id = ?", values)
        conn.commit()
        logger.info("Updated lead #%s: %s", lead_id, list(fields.keys()))
        return get_lead(lead_id)
    finally:
        conn.close()


def delete_lead(lead_id: int) -> bool:
    conn = get_connection()
    try:
        cur = conn.execute("DELETE FROM leads WHERE id = ?", (lead_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


# ── stats ────────────────────────────────────────────────────────────────────

def get_stats() -> dict:
    conn = get_connection()
    try:
        total = conn.execute("SELECT COUNT(*) as c FROM leads").fetchone()["c"]
        avg_score = conn.execute("SELECT AVG(score) as a FROM leads").fetchone()["a"] or 0

        by_platform = rows_to_dicts(
            conn.execute(
                "SELECT platform, COUNT(*) as count FROM leads GROUP BY platform ORDER BY count DESC"
            ).fetchall()
        )
        by_status = rows_to_dicts(
            conn.execute(
                "SELECT status, COUNT(*) as count FROM leads GROUP BY status ORDER BY count DESC"
            ).fetchall()
        )
        top_leads = rows_to_dicts(
            conn.execute(
                "SELECT id, name, platform, score, source_url FROM leads ORDER BY score DESC LIMIT 5"
            ).fetchall()
        )
        recent = rows_to_dicts(
            conn.execute(
                "SELECT id, name, platform, score, created_at FROM leads ORDER BY created_at DESC LIMIT 5"
            ).fetchall()
        )
        history = rows_to_dicts(
            conn.execute(
                "SELECT * FROM scrape_history ORDER BY timestamp DESC LIMIT 10"
            ).fetchall()
        )

        return {
            "total_leads": total,
            "average_score": round(avg_score, 1),
            "by_platform": by_platform,
            "by_status": by_status,
            "top_leads": top_leads,
            "recent_leads": recent,
            "recent_scrapes": history,
        }
    finally:
        conn.close()


# ── search configs ───────────────────────────────────────────────────────────

def add_search_config(keywords: str, platforms: str) -> int:
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO search_configs (keywords, platforms) VALUES (?, ?)",
            (keywords, platforms),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def get_search_configs() -> list[dict]:
    conn = get_connection()
    try:
        return rows_to_dicts(
            conn.execute("SELECT * FROM search_configs ORDER BY created_at DESC").fetchall()
        )
    finally:
        conn.close()


def delete_search_config(config_id: int) -> bool:
    conn = get_connection()
    try:
        cur = conn.execute("DELETE FROM search_configs WHERE id = ?", (config_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


# ── scrape history ───────────────────────────────────────────────────────────

def log_scrape(platform: str, query: str, results_count: int) -> int:
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO scrape_history (platform, query, results_count) VALUES (?, ?, ?)",
            (platform, query, results_count),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


# ── bootstrap ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    init_db()
    print(f"Database ready at {DATABASE_PATH}")
