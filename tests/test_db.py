from datetime import datetime, timedelta, timezone

from hotelfinder import db, demo
from hotelfinder.models import EngineDetection, Place


def test_schema_is_idempotent(tmp_path):
    path = tmp_path / "t.db"
    db.connect(path).close()
    db.connect(path).close()


def test_seed_demo_and_list(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    assert demo.seed(conn) == 8
    places = db.list_places(conn)
    assert len(places) == 8
    assert all(p.source == "demo" for p in places)
    assert all("example.com" in p.website for p in places if p.website)


def test_expired_google_details_are_purged_but_ids_kept(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    old = datetime.now(timezone.utc) - db.PLACE_DETAILS_TTL - timedelta(minutes=1)
    db.upsert_place(conn, Place(place_id="g1", name="Real Inn"), now=old)
    demo.seed(conn)
    assert db.purge_expired_details(conn) == 1
    assert {p.place_id for p in db.list_places(conn)} == {f"demo-00{i}" for i in range(1, 9)}
    assert conn.execute("SELECT 1 FROM properties WHERE place_id='g1'").fetchone()


def test_engine_distribution(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    demo.seed(conn)
    now = datetime.now(timezone.utc)
    for pid, eng in [("demo-001", "cloudbeds"), ("demo-002", "cloudbeds"), ("demo-003", "unknown")]:
        db.save_detection(conn, EngineDetection(place_id=pid, engine=eng, confidence=0.9, detected_at=now))
    assert db.engine_distribution(conn) == [("cloudbeds", 2), ("unknown", 1)]
