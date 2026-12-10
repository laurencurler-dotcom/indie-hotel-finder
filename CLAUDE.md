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
- Live runs (Google + inn sites) happen on the owner's machine; the cloud session that
  built this had no network access to those hosts.
- Crawling: robots.txt, 1 req / 2 s / domain, backoff on 429, honest user agent, never
  bypass CAPTCHAs or bot detection. Prefer `unknown` over a confident wrong answer.

## Commands
- Install: `pip install -e '.[dev]'`
- Tests: `pytest -q`
- CLI: `hotelfinder --help`
