"""Load the fictional demo dataset (demo/harbor_point.yaml).

Everything in it is invented: the town, the inns, the coordinates. Websites use the
reserved example.com domain and phone numbers use the reserved 555-01xx range. This is
what the repo ships for tests, the README and screenshots, so no Google data or real
inn pages are ever published.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import yaml

from . import db
from .models import Place

DEMO_FILE = Path(__file__).resolve().parents[2] / "demo" / "harbor_point.yaml"


def load_demo_places(path: Path = DEMO_FILE) -> list[Place]:
    data = yaml.safe_load(path.read_text())
    return [Place(source="demo", **p) for p in data["places"]]


def seed(conn: sqlite3.Connection, path: Path = DEMO_FILE) -> int:
    places = load_demo_places(path)
    for p in places:
        db.upsert_place(conn, p)
    conn.commit()
    return len(places)
