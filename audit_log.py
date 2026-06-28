"""Structured audit log for Provenance Guard (SQLite).

Every attribution decision and every appeal is appended here. The table is wide
enough to hold both event types and the full decision record (per-signal scores,
combined score, confidence, verdict, label). Rich/variable fields (LLM rationale,
which stylometric features fired, appeal reasoning, links) are stored as JSON in
the `signals` and `detail` columns.

This is the canonical record the project rubric reads. Exposed read-only via
GET /log in app.py.
"""

import json
import sqlite3
from datetime import datetime, timezone

DB_PATH = "audit_log.db"


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    """Create the tables if they don't exist. Safe to call on every boot."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_log (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type     TEXT,    -- 'classification' | 'appeal'
                content_id     TEXT,
                creator_id     TEXT,
                timestamp      TEXT,
                attribution    TEXT,    -- 'likely_ai' | 'likely_human' | 'uncertain'
                confidence     REAL,
                llm_score      REAL,    -- p_ai from the LLM signal
                style_score    REAL,    -- p_ai from stylometry (M4); NULL in M3
                p_ai_combined  REAL,    -- fused score (M4); == llm_score in M3
                label_variant  TEXT,
                status         TEXT,    -- 'classified' | 'under_review'
                signals        TEXT,    -- JSON: per-signal detail
                detail         TEXT     -- JSON: rationale, appeal reason, links, etc.
            )
            """
        )
        # Current state per piece of content (the appeal workflow reads/updates this).
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS content (
                content_id     TEXT PRIMARY KEY,
                creator_id     TEXT,
                status         TEXT,    -- 'classified' | 'under_review'
                attribution    TEXT,
                confidence     REAL,
                p_ai_combined  REAL,
                appeal_filed   INTEGER DEFAULT 0,
                created_at     TEXT,
                updated_at     TEXT
            )
            """
        )


def log_event(entry: dict) -> None:
    """Append one structured entry. Missing columns default to NULL.

    `signals` and `detail` may be passed as Python dicts; they are JSON-encoded.
    A `timestamp` is stamped here if the caller didn't provide one.
    """
    row = {
        "event_type": entry.get("event_type"),
        "content_id": entry.get("content_id"),
        "creator_id": entry.get("creator_id"),
        "timestamp": entry.get("timestamp") or _utcnow(),
        "attribution": entry.get("attribution"),
        "confidence": entry.get("confidence"),
        "llm_score": entry.get("llm_score"),
        "style_score": entry.get("style_score"),
        "p_ai_combined": entry.get("p_ai_combined"),
        "label_variant": entry.get("label_variant"),
        "status": entry.get("status"),
        "signals": json.dumps(entry.get("signals")) if entry.get("signals") is not None else None,
        "detail": json.dumps(entry.get("detail")) if entry.get("detail") is not None else None,
    }
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO audit_log (
                event_type, content_id, creator_id, timestamp, attribution,
                confidence, llm_score, style_score, p_ai_combined, label_variant,
                status, signals, detail
            ) VALUES (
                :event_type, :content_id, :creator_id, :timestamp, :attribution,
                :confidence, :llm_score, :style_score, :p_ai_combined, :label_variant,
                :status, :signals, :detail
            )
            """,
            row,
        )


def read_log(limit: int = 20, content_id: str | None = None) -> list[dict]:
    """Return most-recent entries (newest first), JSON columns decoded back to objects."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        if content_id:
            rows = conn.execute(
                "SELECT * FROM audit_log WHERE content_id = ? ORDER BY id DESC LIMIT ?",
                (content_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()

    out = []
    for row in rows:
        d = dict(row)
        for col in ("signals", "detail"):
            if d.get(col):
                d[col] = json.loads(d[col])
        out.append(d)
    return out


def upsert_content(entry: dict) -> None:
    """Record/refresh a piece of content's current state (called on classification)."""
    now = _utcnow()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO content (content_id, creator_id, status, attribution, confidence,
                                 p_ai_combined, appeal_filed, created_at, updated_at)
            VALUES (:content_id, :creator_id, :status, :attribution, :confidence,
                    :p_ai_combined, 0, :now, :now)
            ON CONFLICT(content_id) DO UPDATE SET
                status=excluded.status, attribution=excluded.attribution,
                confidence=excluded.confidence, p_ai_combined=excluded.p_ai_combined,
                updated_at=excluded.updated_at
            """,
            {**entry, "now": now},
        )


def get_content(content_id: str) -> dict | None:
    """Return the current state row for a content_id, or None if unknown."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM content WHERE content_id = ?", (content_id,)
        ).fetchone()
    return dict(row) if row else None


def mark_under_review(content_id: str) -> None:
    """Flip a content's status to 'under_review' and flag that an appeal was filed."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "UPDATE content SET status='under_review', appeal_filed=1, updated_at=? "
            "WHERE content_id=?",
            (_utcnow(), content_id),
        )


def find_classification(content_id: str) -> dict | None:
    """Return the original classification entry for a content_id, or None."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM audit_log WHERE content_id = ? AND event_type = 'classification' "
            "ORDER BY id ASC LIMIT 1",
            (content_id,),
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    for col in ("signals", "detail"):
        if d.get(col):
            d[col] = json.loads(d[col])
    return d
