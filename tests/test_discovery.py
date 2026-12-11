"""Discovery tests against a fake Places API (no network, no real Google data)."""

import json
from datetime import date

import httpx
import pytest

from hotelfinder import db, discovery
from hotelfinder.config import load_config

VIEWPORT = {"low": {"latitude": 41.94, "longitude": -70.46},
            "high": {"latitude": 41.96, "longitude": -70.44}}


def fake_place(i, name, types=("inn", "lodging"), status="OPERATIONAL"):
    return {"id": f"fake-{i}", "displayName": {"text": name},
            "location": {"latitude": 41.95, "longitude": -70.45},
            "types": list(types), "businessStatus": status,
            "websiteUri": f"https://site{i}.example.com/", "rating": 4.5,
            "userRatingCount": 100 - i}


class FakePlaces:
    def __init__(self):
        self.calls = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        mask = request.headers["X-Goog-FieldMask"]
        self.calls.append((body, mask))
        assert request.headers["X-Goog-Api-Key"] == "test-key"
        if "viewport" in mask:
            return httpx.Response(200, json={"places": [{"id": "town", "viewport": VIEWPORT}]})
        assert body["locationRestriction"]["rectangle"] == VIEWPORT
        if body["textQuery"].startswith("inn"):
            if "pageToken" not in body:
                return httpx.Response(200, json={"places": [
                    fake_place(1, "Gull Inn"), fake_place(2, "Hampton Inn Somewhere"),
                ], "nextPageToken": "p2"})
            return httpx.Response(200, json={"places": [
                fake_place(3, "Old Closed Inn", status="CLOSED_PERMANENTLY"),
                fake_place(4, "Inn Tavern Restaurant", types=("restaurant",)),
            ]})
        # every other query returns one overlapping place and one new one
        return httpx.Response(200, json={"places": [fake_place(1, "Gull Inn"),
                                                    fake_place(5, "Saltbox Guest House")]})


@pytest.fixture
def cfg():
    return load_config(None, {"destination": "Harbor Point, MA",
                              "check_in": date(2027, 6, 1), "check_out": date(2027, 6, 3)})


def make_client(fake):
    return discovery.PlacesClient("test-key", http=httpx.Client(transport=httpx.MockTransport(fake.handler)),
                                  backoff_s=0)


def test_discover_filters_dedupes_and_logs_cost(tmp_path, cfg):
    fake = FakePlaces()
    conn = db.connect(tmp_path / "t.db")
    rep = discovery.discover(cfg, conn, make_client(fake))
    assert sorted(p.name for p in db.list_places(conn)) == ["Gull Inn", "Saltbox Guest House"]
    assert rep.dropped["chain"] == ["Hampton Inn Somewhere"]
    assert rep.dropped["closed"] == ["Old Closed Inn"]
    assert rep.dropped["not lodging"] == ["Inn Tavern Restaurant"]
    # 1 area call + 2 pages for 'inn' + 1 page for each of the other 5 queries
    assert rep.requests == {"text_search_pro": 1, "text_search_enterprise": 7}
    assert len(fake.calls) == 8
    logged = conn.execute("SELECT COUNT(*) FROM api_costs").fetchone()[0]
    assert logged == 8
    # Every lodging call requests the website/phone/rating fields in one go.
    assert all("places.websiteUri" in m for b, m in fake.calls[1:])


def test_second_run_uses_cache(tmp_path, cfg):
    fake = FakePlaces()
    conn = db.connect(tmp_path / "t.db")
    discovery.discover(cfg, conn, make_client(fake))
    n = len(fake.calls)
    rep = discovery.discover(cfg, conn, make_client(fake))
    assert len(fake.calls) == n
    assert rep.est_usd == 0 and rep.cache_hits == 1 + len(discovery.LODGING_QUERIES)
    assert rep.kept == 2


def test_budget_cap_blocks_before_spending(tmp_path, cfg):
    cfg.max_cost_usd = 0.10
    fake = FakePlaces()
    with pytest.raises(discovery.BudgetExceeded):
        discovery.discover(cfg, db.connect(tmp_path / "t.db"), make_client(fake))
    assert fake.calls == []


def test_retries_on_429():
    responses = iter([httpx.Response(429), httpx.Response(200, json={"places": []})])
    client = discovery.PlacesClient("k", http=httpx.Client(
        transport=httpx.MockTransport(lambda r: next(responses))), backoff_s=0)
    assert client.search({}, "places.id") == {"places": []}


def test_expand_viewport_grows_box():
    big = discovery.expand_viewport(VIEWPORT, 1.0)
    assert big["low"]["latitude"] < VIEWPORT["low"]["latitude"]
    assert big["high"]["longitude"] > VIEWPORT["high"]["longitude"]


def test_name_rescues_mistyped_small_inn():
    from hotelfinder.models import Place
    assert discovery.looks_like_lodging(Place(place_id="a", name="Hideawayhill Accomodations",
                                              types=["point_of_interest"]))
    assert not discovery.looks_like_lodging(Place(place_id="b", name="Inn Tavern Restaurant",
                                                  types=["restaurant"]))
    assert not discovery.looks_like_lodging(Place(place_id="c", name="Lobster Pot",
                                                  types=["restaurant"]))


def test_discovery_does_not_cap_by_reviews(tmp_path, cfg):
    cfg.max_properties = 1
    rep = discovery.discover(cfg, db.connect(tmp_path / "t.db"), make_client(FakePlaces()))
    assert rep.kept >= 2


def test_aggregator_listings_are_dropped():
    assert discovery.is_aggregator("https://www.bluepillow.com/search/123")
    assert discovery.is_aggregator("https://www.airbnb.com/rooms/1")
    assert not discovery.is_aggregator("https://gull-lantern.example.com/")
    assert not discovery.is_aggregator(None)
