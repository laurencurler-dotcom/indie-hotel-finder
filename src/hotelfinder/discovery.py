"""Stage 1: discover independent lodging with Google Places API (New) Text Search.

Cost strategy
- Every field we need is requested in Text Search itself (field mask), so there are
  no separate Place Details calls.
- One cheap call finds the destination's map viewport; lodging searches are then
  restricted to that rectangle.
- Identical searches are not repeated within db.PLACE_DETAILS_TTL.
- `plan()` lists every call and its estimated cost before anything is spent, and the
  run aborts if the estimate exceeds the configured budget.

Prices are list prices per 1,000 requests at the time of writing; verify against
https://developers.google.com/maps/billing-and-pricing/pricing before relying on them.
Google also gives a free monthly allowance per SKU, which a personal run usually fits.
"""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime

import httpx

from . import db
from .config import SearchConfig
from .models import Place

SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"

# Text Search SKUs, USD per 1,000 requests (verify; see module docstring).
SKU_PRICE_PER_1000 = {"text_search_pro": 32.0, "text_search_enterprise": 35.0}

# Viewport lookup: Pro-tier fields only.
AREA_FIELDS = "places.id,places.displayName,places.location,places.viewport"

# Lodging search: websiteUri / phone / rating push this into the Enterprise SKU.
LODGING_FIELDS = ",".join([
    "places.id", "places.displayName", "places.formattedAddress", "places.location",
    "places.types", "places.primaryType", "places.websiteUri",
    "places.nationalPhoneNumber", "places.rating", "places.userRatingCount",
    "places.businessStatus", "nextPageToken",
])

LODGING_QUERIES = ["inn", "bed and breakfast", "guest house", "boutique hotel",
                   "cottages", "lodging"]
MAX_PAGES = 3  # Text Search returns at most 60 results (3 pages of 20) per query.

LODGING_TYPES = {
    "lodging", "hotel", "inn", "bed_and_breakfast", "guest_house", "motel",
    "resort_hotel", "cottage", "hostel", "extended_stay_hotel", "budget_japanese_inn",
    "farmstay", "private_guest_room", "campground", "rv_park",
}

# Small inns are often mis-typed in Google (e.g. only "point_of_interest"); keep them
# if the name says they're lodging.
LODGING_NAME_WORDS = ("inn", "b&b", "bed and breakfast", "bed & breakfast", "guest house",
                      "guesthouse", "accommodations", "accomodations", "lodge", "lodging",
                      "cottage", "suites", "hotel", "motel", "rooms")


NON_LODGING_TYPES = {"restaurant", "bar", "cafe", "food", "meal_takeaway", "night_club",
                     "store", "real_estate_agency"}


def looks_like_lodging(p: Place) -> bool:
    if LODGING_TYPES.intersection(p.types):
        return True
    if NON_LODGING_TYPES.intersection(p.types):
        return False
    name = f" {p.name.lower()} "
    return any(f" {w} " in name or name.strip().endswith(w) for w in LODGING_NAME_WORDS)


# Listings whose "website" is an aggregator/rental platform aren't independents with their
# own booking flow; the user already covers those sites.
AGGREGATOR_DOMAINS = ("airbnb.", "vrbo.", "booking.com", "expedia.", "hotels.com",
                      "tripadvisor.", "bluepillow.", "trivago.", "kayak.", "agoda.",
                      "homeaway.", "evolve.com", "hipcamp.", "priceline.")


def is_aggregator(website: str | None) -> bool:
    w = (website or "").lower()
    return any(d in w for d in AGGREGATOR_DOMAINS)


USER_AGENT = "indie-hotel-finder/0.1 (personal research tool)"


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class PlannedCall:
    purpose: str
    sku: str
    max_requests: int

    @property
    def max_usd(self) -> float:
        return self.max_requests * SKU_PRICE_PER_1000[self.sku] / 1000


@dataclass
class DiscoveryReport:
    run_id: str
    requests: dict[str, int] = field(default_factory=dict)  # sku -> count
    cache_hits: int = 0
    found: int = 0
    kept: int = 0
    dropped: dict[str, list[str]] = field(default_factory=dict)  # reason -> names

    @property
    def est_usd(self) -> float:
        return sum(n * SKU_PRICE_PER_1000[s] / 1000 for s, n in self.requests.items())

    def drop(self, reason: str, name: str) -> None:
        self.dropped.setdefault(reason, []).append(name)


def plan(cfg: SearchConfig) -> list[PlannedCall]:
    calls = [PlannedCall(f"find map area for '{cfg.destination}'", "text_search_pro", 1)]
    calls += [PlannedCall(f"search '{q}' in area", "text_search_enterprise", MAX_PAGES)
              for q in LODGING_QUERIES]
    return calls


def plan_max_usd(cfg: SearchConfig) -> float:
    return sum(c.max_usd for c in plan(cfg))


def _query_key(*parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:32]


def parse_place(raw: dict) -> Place:
    loc = raw.get("location") or {}
    return Place(
        place_id=raw["id"],
        name=(raw.get("displayName") or {}).get("text") or "(unnamed)",
        address=raw.get("formattedAddress"),
        lat=loc.get("latitude"),
        lng=loc.get("longitude"),
        phone=raw.get("nationalPhoneNumber"),
        website=raw.get("websiteUri"),
        rating=raw.get("rating"),
        review_count=raw.get("userRatingCount"),
        types=raw.get("types") or [],
        business_status=raw.get("businessStatus"),
    )


def expand_viewport(vp: dict, km: float) -> dict:
    """Pad a {low, high} viewport by roughly `km` on every side."""
    if km <= 0:
        return vp
    dlat = km / 111.0
    mid_lat = (vp["low"]["latitude"] + vp["high"]["latitude"]) / 2
    dlng = km / (111.0 * max(math.cos(math.radians(mid_lat)), 0.01))
    return {
        "low": {"latitude": vp["low"]["latitude"] - dlat, "longitude": vp["low"]["longitude"] - dlng},
        "high": {"latitude": vp["high"]["latitude"] + dlat, "longitude": vp["high"]["longitude"] + dlng},
    }


class PlacesClient:
    def __init__(self, api_key: str, http: httpx.Client | None = None,
                 max_retries: int = 3, backoff_s: float = 2.0):
        self.http = http or httpx.Client(timeout=30)
        self.api_key = api_key
        self.max_retries = max_retries
        self.backoff_s = backoff_s

    def search(self, body: dict, field_mask: str) -> dict:
        headers = {
            "X-Goog-Api-Key": self.api_key,
            "X-Goog-FieldMask": field_mask,
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        }
        for attempt in range(self.max_retries + 1):
            resp = self.http.post(SEARCH_URL, headers=headers, json=body)
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                time.sleep(self.backoff_s * (2 ** attempt))
                continue
            if resp.status_code >= 400:
                detail = resp.text[:300]
                raise RuntimeError(f"Places API error {resp.status_code}: {detail}")
            return resp.json()
        raise RuntimeError("unreachable")


def discover(cfg: SearchConfig, conn: sqlite3.Connection, client: PlacesClient,
             radius_km: float = 0.0, now: datetime | None = None) -> DiscoveryReport:
    """Run discovery, store results, return a report. Raises BudgetExceeded."""
    now = now or db.utcnow()
    report = DiscoveryReport(run_id=uuid.uuid4().hex[:12])

    worst_case = plan_max_usd(cfg)
    if worst_case > cfg.max_cost_usd:
        raise BudgetExceeded(
            f"Worst-case Places cost ${worst_case:.2f} exceeds max_cost_usd ${cfg.max_cost_usd:.2f}")

    db.purge_expired_details(conn, now)

    def call(sku: str, body: dict, mask: str) -> dict:
        data = client.search(body, mask)
        report.requests[sku] = report.requests.get(sku, 0) + 1
        conn.execute(
            "INSERT INTO api_costs (run_id, service, sku, units, est_usd, at) VALUES (?,?,?,?,?,?)",
            (report.run_id, "google_places", sku, 1, SKU_PRICE_PER_1000[sku] / 1000, now.isoformat()),
        )
        return data

    # 1. Destination viewport (cached like any other query).
    area_key = _query_key("area", cfg.destination)
    row = conn.execute("SELECT place_ids FROM places_queries WHERE query_key=?", (area_key,)).fetchone()
    if row:
        viewport = json.loads(row["place_ids"])["viewport"]
        report.cache_hits += 1
    else:
        data = call("text_search_pro", {"textQuery": cfg.destination, "pageSize": 1}, AREA_FIELDS)
        places = data.get("places") or []
        if not places or "viewport" not in places[0]:
            raise RuntimeError(f"Could not find a map area for '{cfg.destination}'")
        viewport = places[0]["viewport"]
        conn.execute("INSERT OR REPLACE INTO places_queries VALUES (?,?,?,?)",
                     (area_key, cfg.destination, json.dumps({"viewport": viewport}), now.isoformat()))
    rect = expand_viewport(viewport, radius_km)

    # 2. Lodging searches, paged, de-duplicated by place_id.
    seen: dict[str, Place] = {}
    for q in LODGING_QUERIES:
        text = f"{q} in {cfg.destination}"
        key = _query_key("lodging", text, rect)
        row = conn.execute("SELECT place_ids FROM places_queries WHERE query_key=?", (key,)).fetchone()
        if row:
            # Cached raw results (all of them, pre-filter); expire with the same TTL.
            report.cache_hits += 1
            for d in json.loads(row["place_ids"]):
                seen.setdefault(d["place_id"], Place(**d))
            continue
        results: list[Place] = []
        token = None
        for _ in range(MAX_PAGES):
            body = {"textQuery": text, "pageSize": 20, "locationRestriction": {"rectangle": rect}}
            if token:
                body["pageToken"] = token
            data = call("text_search_enterprise", body, LODGING_FIELDS)
            for raw in data.get("places") or []:
                p = parse_place(raw)
                results.append(p)
                seen.setdefault(p.place_id, p)
            token = data.get("nextPageToken")
            if not token:
                break
        conn.execute("INSERT OR REPLACE INTO places_queries VALUES (?,?,?,?)",
                     (key, text, json.dumps([p.model_dump() for p in results]), now.isoformat()))

    report.found = len(seen)

    # 3. Filter to independent, open lodging.
    kept: list[Place] = []
    for p in seen.values():
        if not looks_like_lodging(p):
            report.drop("not lodging", p.name)
        elif p.business_status and p.business_status != "OPERATIONAL":
            report.drop("closed", p.name)
        elif is_aggregator(p.website):
            report.drop("aggregator listing", p.name)
        elif cfg.is_chain(p.name):
            report.drop("chain", p.name)
        elif cfg.is_excluded(p.name, p.website):
            report.drop("excluded by you", p.name)
        else:
            kept.append(p)

    # No cap here: discovery is cheap, and capping by review count would drop exactly the
    # small inns this tool exists to find. `max_properties` limits the costly later
    # stages (site fetching, availability checks) instead.
    for p in kept:
        db.upsert_place(conn, p, now)
    conn.commit()
    report.kept = len(kept)
    return report
