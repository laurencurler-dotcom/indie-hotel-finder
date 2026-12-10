"""SQLite storage.

Data-retention rule (Google Maps Platform terms): only Google place IDs are kept
indefinitely (`properties`). Other Places content (`place_details`) is a short-lived
working copy that expires after PLACE_DETAILS_TTL and is refetched on the next run.
Data this tool produces itself (engine detections, availability checks, fetch log)
is kept. The database file is git-ignored and must never be published.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .models import AvailabilityResult, EngineDetection, Place

DEFAULT_DB_PATH = Path("data/hotelfinder.db")
PLACE_DETAILS_TTL = timedelta(hours=24)

SCHEMA = """
CREATE TABLE IF NOT EXISTS properties (
    place_id      TEXT PRIMARY KEY,
    source        TEXT NOT NULL DEFAULT 'google_places',
    first_seen_at TEXT NOT NULL,
    last_seen_at  TEXT NOT NULL
);

-- Short-lived copy of Places content; see module docstring.
CREATE TABLE IF NOT EXISTS place_details (
    place_id        TEXT PRIMARY KEY REFERENCES properties(place_id) ON DELETE CASCADE,
    name            TEXT NOT NULL,
    address         TEXT,
    lat             REAL,
    lng             REAL,
    phone           TEXT,
    website         TEXT,
    rating          REAL,
    review_count    INTEGER,
    types           TEXT,           -- JSON list
    business_status TEXT,
    fetched_at      TEXT NOT NULL
);

-- Which searches have been run, so an identical search isn't repeated (and paid for)
-- within the TTL.
CREATE TABLE IF NOT EXISTS places_queries (
    query_key   TEXT PRIMARY KEY,   -- hash of query text + area + type
    query_text  TEXT NOT NULL,
    place_ids   TEXT NOT NULL,      -- JSON: raw results (Places content, same TTL)
    fetched_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS engine_detections (
    place_id     TEXT PRIMARY KEY REFERENCES properties(place_id) ON DELETE CASCADE,
    engine       TEXT NOT NULL,
    confidence   REAL NOT NULL,
    booking_url  TEXT,
    evidence     TEXT,              -- JSON list of matched patterns
    detected_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS availability_results (
    place_id    TEXT NOT NULL REFERENCES properties(place_id) ON DELETE CASCADE,
    check_in    TEXT NOT NULL,
    check_out   TEXT NOT NULL,
    adults      INTEGER NOT NULL,
    children    INTEGER NOT NULL,
    status      TEXT NOT NULL,
    rooms       TEXT NOT NULL,      -- JSON list of Room
    method      TEXT NOT NULL,
    notes       TEXT,
    checked_at  TEXT NOT NULL,
    PRIMARY KEY (place_id, check_in, check_out, adults, children)
);

CREATE TABLE IF NOT EXISTS fetch_log (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    url            TEXT NOT NULL,
    domain         TEXT NOT NULL,
    http_status    INTEGER,
    robots_allowed INTEGER,
    bytes          INTEGER,
    error          TEXT,
    fetched_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS api_costs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      TEXT NOT NULL,
    service     TEXT NOT NULL,      -- 'google_places' | 'anthropic'
    sku         TEXT,
    units       INTEGER NOT NULL,
    est_usd     REAL NOT NULL,
    at          TEXT NOT NULL
);
"""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def connect(path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def upsert_place(conn: sqlite3.Connection, p: Place, now: datetime | None = None) -> None:
    now_s = (now or utcnow()).isoformat()
    conn.execute(
        """INSERT INTO properties (place_id, source, first_seen_at, last_seen_at)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(place_id) DO UPDATE SET last_seen_at = excluded.last_seen_at""",
        (p.place_id, p.source, now_s, now_s),
    )
    conn.execute(
        """INSERT OR REPLACE INTO place_details
           (place_id, name, address, lat, lng, phone, website, rating, review_count,
            types, business_status, fetched_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (p.place_id, p.name, p.address, p.lat, p.lng, p.phone, p.website, p.rating,
         p.review_count, json.dumps(p.types), p.business_status, now_s),
    )


def purge_expired_details(conn: sqlite3.Connection, now: datetime | None = None) -> int:
    """Delete Places content older than the TTL. Demo rows are never purged."""
    cutoff = ((now or utcnow()) - PLACE_DETAILS_TTL).isoformat()
    cur = conn.execute(
        """DELETE FROM place_details WHERE fetched_at < ? AND place_id IN
           (SELECT place_id FROM properties WHERE source = 'google_places')""",
        (cutoff,),
    )
    conn.execute("DELETE FROM places_queries WHERE fetched_at < ?", (cutoff,))
    return cur.rowcount


def list_places(conn: sqlite3.Connection) -> list[Place]:
    rows = conn.execute(
        """SELECT d.*, p.source FROM place_details d JOIN properties p USING (place_id)
           ORDER BY d.name"""
    ).fetchall()
    return [
        Place(
            place_id=r["place_id"], name=r["name"], address=r["address"], lat=r["lat"],
            lng=r["lng"], phone=r["phone"], website=r["website"], rating=r["rating"],
            review_count=r["review_count"], types=json.loads(r["types"] or "[]"),
            business_status=r["business_status"], source=r["source"],
        )
        for r in rows
    ]


def save_detection(conn: sqlite3.Connection, d: EngineDetection) -> None:
    conn.execute(
        """INSERT OR REPLACE INTO engine_detections
           (place_id, engine, confidence, booking_url, evidence, detected_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (d.place_id, d.engine, d.confidence, d.booking_url, json.dumps(d.evidence),
         d.detected_at.isoformat()),
    )


def engine_distribution(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    rows = conn.execute(
        "SELECT engine, COUNT(*) AS n FROM engine_detections GROUP BY engine ORDER BY n DESC, engine"
    ).fetchall()
    return [(r["engine"], r["n"]) for r in rows]


def save_availability(conn: sqlite3.Connection, r: AvailabilityResult, check_in: str,
                      check_out: str, adults: int, children: int) -> None:
    conn.execute(
        """INSERT OR REPLACE INTO availability_results
           (place_id, check_in, check_out, adults, children, status, rooms, method,
            notes, checked_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (r.property_id, check_in, check_out, adults, children, r.status,
         json.dumps([room.model_dump() for room in r.rooms]), r.method, r.notes,
         r.checked_at.isoformat()),
    )
