# CLAUDE.md

Build spec: independent-hotel availability finder (see README for overview).
Work milestone by milestone; stop after milestone 3 to review the engine distribution.

## Decisions (agreed with the owner)
- Public portfolio repo. Never commit `.env`, the SQLite DB, Google Places data, or
  copies of real inn web pages. Test fixtures are synthetic (engine markers only).
- Bring your own key: every user supplies their own Google key via `.env`.
- Places data: keep only place IDs long term; other fields expire after 24 h
  (`db.PLACE_DETAILS_TTL`). Discovery requests all needed fields in Text Search
  (no separate Place Details calls).
- Map: Google Maps JavaScript API (Places data may only be shown on a Google map).
  The map is the location tool: no distance, travel-time or "miles from centre"
  calculations.
- No hosted live demo; README screenshots use the fictional Harbor Point dataset.
- Live runs happen in the owner's "indie-hotel-finder" cloud environment: it allows
  places.googleapis.com, maps.googleapis.com and maps.gstatic.com, and holds
  GOOGLE_PLACES_API_KEY as an env var (never print it). Inn websites are not yet
  allowed (milestone 3 decision pending). Real-data screenshots stay out of the repo.
- Discovery keeps every independent it finds (no review-count cap); drops chains,
  closed places, aggregator listings (Airbnb, Bluepillow, ...), and non-lodging types.
- Crawling: robots.txt, 1 req / 2 s / domain, backoff on 429, honest user agent, never
  bypass CAPTCHAs or bot detection. Prefer `unknown` over a confident wrong answer.

## Commands
- Install: `pip install -e '.[dev]'`
- Tests: `pytest -q`
- CLI: `hotelfinder --help`
