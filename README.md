# indie-hotel-finder

Find small independent lodging (inns, B&Bs, guesthouses, boutique hotels) that the big
booking sites miss, check live availability on each property's **own** booking page,
and see the results on a map.

> Status: **milestone 2 of 7**: discovery via Google Places and a map page.
> Booking-engine detection comes next.

## Why

Last-minute trips push you toward chains and surge prices on the big platforms, while
many local inns aren't listed there at all. Checking ~50 inn websites by hand is slow.
Most small inns share a handful of booking engines, so this tool detects the engine
once and uses a cheap, deterministic reader for it. It only falls back to an AI browser
agent, or to a "call these" list, when it has to.

```
Discover -> Detect booking engine -> Check availability -> Rank -> Map + shortlist
(Places)    (HTML fingerprint)       1. engine adapter
                                     2. AI browser agent
                                     3. call/email list
```

## Quick start

Requires Python 3.11+.

```bash
git clone https://github.com/laurencurler-dotcom/indie-hotel-finder.git
cd indie-hotel-finder
python -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'
```

Try it with the fictional demo data (no API key needed):

```bash
hotelfinder seed-demo
hotelfinder list
```

For a real search, bring your own keys:

```bash
cp .env.example .env               # add your Google key (never committed)
cp config.example.yaml config.yaml # set destination, dates, budget
hotelfinder show-config            # checks the config and that keys are set
hotelfinder discover --dry-run     # planned Google calls + worst-case cost, spends nothing
hotelfinder discover               # search (about $0.66 worst case per destination)
hotelfinder list                   # table of independents found
hotelfinder map                    # writes output/map.html: open it in a browser
```

`map` also works on the demo data. The generated page contains your key, so it's
written to the git-ignored `output/` folder; don't publish it.

## Your own API key

Each user supplies their own Google Cloud key; nothing in this repo uses the
author's. Enable **Places API (New)** and **Maps JavaScript API**, restrict the key to
those two APIs, and set a budget alert plus daily quota caps in Google Cloud. A
destination search costs roughly $0.50 and usually falls inside Google's free monthly
allowance.

## Data and terms

- **Google Places data is not stored long term.** Only place IDs are kept; names,
  addresses, ratings and so on expire after 24 hours and are refetched. Nothing from
  Google is committed to this repo.
- **Demo data is fictional.** `demo/harbor_point.yaml` holds invented inns in an
  invented town, "Harbor Point" (example.com websites, 555-01xx phone numbers). The
  pins sit on public streets in Chatham, MA so the map has real roads under them;
  no real inn or business is represented.
- **Polite crawling.** Honors robots.txt, 1 request per 2 s per site, an honest user
  agent, and no CAPTCHA or bot-detection bypassing. Blocked sites go to the call list.
- **Availability is a snapshot.** Always confirm on the inn's live booking page.

## Roadmap

1. ~~Scaffold, config, SQLite schema, CLI~~
2. ~~Discovery via Google Places, plus a first map of results~~
3. Booking-engine detection and engine distribution
4. Adapter for the most common engine
5. AI browser-agent fallback (with step, token and cost caps)
6. Ranking, map page, shortlist and call list
7. More engine adapters

### Planned results view

People scan the first few results, not fifty, and they want different things: some
sort by price, others want the best-reviewed B&B in town. So discovery keeps every
independent place it finds, and the results page does the narrowing:

- **10 at a time**, with "show 10 more" (no pagination).
- **Only places with rooms for your dates and under your budget**, once availability
  checks exist. That filter does most of the narrowing.
- **Three sorts:** *Best match* (default; blends price, rating and review count),
  *Lowest price*, and *Top rated*.
- **Price comes from the inn's own booking page** (the real nightly rate for your
  dates). Google Places gives no price for small lodging: in a Provincetown test,
  0 of 63 places had a price level or price range.
- **"Top rated" adjusts for few reviews**: a 5.0 from 12 reviews is pulled toward the
  town's average, so it doesn't outrank a 4.8 from 400.
- **Google's stars are guest ratings, not hotel class**; the page labels them that way.
- Places whose price can't be read go to the call list rather than getting a guess.
