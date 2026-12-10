"""Generate a self-contained HTML page: Google map with a pin per property, linked to
a results list. Google Places content may only be shown on a Google map, hence the
Maps JavaScript API. The page embeds the *user's own* key and is written to the
git-ignored output/ folder; never commit a generated page.
"""

from __future__ import annotations

import json
from pathlib import Path

from .models import Place

DEFAULT_OUT = Path("output/map.html")

_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
  :root { --ink:#1d2433; --muted:#5d6678; --line:#e3e6ec; --accent:#1a6ef5; --sel:#eef4ff; }
  * { box-sizing:border-box; }
  body { margin:0; font:14px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif; color:var(--ink);
         display:grid; grid-template-columns:minmax(280px,380px) 1fr; height:100vh; }
  aside { overflow:auto; border-right:1px solid var(--line); }
  header { padding:14px 16px; border-bottom:1px solid var(--line); position:sticky; top:0; background:#fff; }
  h1 { font-size:16px; margin:0 0 2px; }
  header p { margin:0; color:var(--muted); font-size:12px; }
  ol { list-style:none; margin:0; padding:0; }
  li { padding:10px 16px; border-bottom:1px solid var(--line); cursor:pointer; }
  li:hover, li.sel { background:var(--sel); }
  li .name { font-weight:600; }
  li .meta { color:var(--muted); font-size:12px; }
  li a { color:var(--accent); }
  #map { height:100vh; }
  #nokey { padding:24px; color:var(--muted); }
  @media (max-width:720px) { body { grid-template-columns:1fr; grid-template-rows:45vh 1fr; }
    aside { order:2; border-right:0; } #map { height:45vh; } }
</style>
</head>
<body>
<aside>
  <header><h1 id="title"></h1><p id="sub"></p></header>
  <ol id="list"></ol>
</aside>
<div id="map"></div>
<script>
const DATA = __DATA__;
const API_KEY = __KEY__;

document.getElementById("title").textContent = DATA.title;
document.getElementById("sub").textContent =
  DATA.places.length + " properties" + (DATA.note ? " · " + DATA.note : "");

const list = document.getElementById("list");
const items = DATA.places.map((p, i) => {
  const li = document.createElement("li");
  const name = document.createElement("div"); name.className = "name"; name.textContent = (i+1) + ". " + p.name;
  const meta = document.createElement("div"); meta.className = "meta";
  const bits = [];
  if (p.rating != null) bits.push("★ " + p.rating.toFixed(1) + " (" + (p.review_count || 0) + ")");
  if (p.phone) bits.push(p.phone);
  meta.textContent = bits.join(" · ");
  li.append(name, meta);
  if (p.website && /^https?:\\/\\//.test(p.website)) {
    const a = document.createElement("a"); a.href = p.website; a.target = "_blank"; a.rel = "noopener";
    a.textContent = "Website"; li.append(a);
  } else {
    const s = document.createElement("div"); s.className = "meta"; s.textContent = "No website: call"; li.append(s);
  }
  list.append(li);
  return li;
});

function select(i, markers, map) {
  items.forEach((el, j) => el.classList.toggle("sel", i === j));
  items[i].scrollIntoView({ block: "nearest" });
  if (markers && markers[i]) { map.panTo(markers[i].position); }
}

if (!API_KEY) {
  const d = document.getElementById("map"); d.id = "nokey";
  d.textContent = "No GOOGLE_PLACES_API_KEY was set when this page was generated, so the map can't load. The list still works.";
  items.forEach((el, i) => el.addEventListener("click", () => select(i)));
} else {
  window.initMap = async () => {
    const { Map, InfoWindow } = await google.maps.importLibrary("maps");
    const { AdvancedMarkerElement, PinElement } = await google.maps.importLibrary("marker");
    const map = new Map(document.getElementById("map"), {
      center: DATA.center, zoom: 14, mapId: "DEMO_MAP_ID", clickableIcons: false });
    const info = new InfoWindow();
    const bounds = new google.maps.LatLngBounds();
    let markers = [];
    const open = (i) => {
      const p = DATA.places[i];
      select(i, markers, map);
      if (!markers[i]) return;
      const div = document.createElement("div");
      const b = document.createElement("strong"); b.textContent = p.name; div.append(b);
      if (p.address) { const a = document.createElement("div"); a.textContent = p.address; div.append(a); }
      info.setContent(div); info.open({ map, anchor: markers[i] });
    };
    markers = DATA.places.map((p, i) => {
      if (p.lat == null || p.lng == null) return null;
      const pin = new PinElement({ glyph: String(i + 1), glyphColor: "#fff" });
      const m = new AdvancedMarkerElement({ map, position: { lat: p.lat, lng: p.lng },
                                            title: p.name, content: pin.element });
      bounds.extend(m.position);
      m.addListener("click", () => open(i));
      return m;
    });
    if (!bounds.isEmpty()) map.fitBounds(bounds, 40);
    items.forEach((el, i) => el.addEventListener("click", () => open(i)));
  };
  const s = document.createElement("script");
  s.src = "https://maps.googleapis.com/maps/api/js?key=" + encodeURIComponent(API_KEY) +
          "&v=weekly&libraries=marker&loading=async&callback=initMap";
  s.async = true;
  s.onerror = () => { document.getElementById("map").textContent = "Google Maps failed to load. Check the key and that Maps JavaScript API is enabled."; };
  document.head.append(s);
}
</script>
</body>
</html>
"""


def _js(value: object) -> str:
    # JSON is valid JS; escape '<' so data can never close the <script> tag.
    return json.dumps(value).replace("<", "\\u003c")


def render(places: list[Place], title: str, api_key: str | None,
           center: dict | None = None, note: str = "") -> str:
    pts = [p for p in places if p.lat is not None and p.lng is not None]
    if center is None and pts:
        center = {"lat": sum(p.lat for p in pts) / len(pts), "lng": sum(p.lng for p in pts) / len(pts)}
    data = {
        "title": title,
        "note": note,
        "center": center or {"lat": 0, "lng": 0},
        "places": [p.model_dump(include={"name", "address", "lat", "lng", "phone", "website",
                                         "rating", "review_count"}) for p in places],
    }
    safe_title = title.replace("&", "&amp;").replace("<", "&lt;")
    return (_TEMPLATE.replace("__TITLE__", safe_title)
            .replace("__DATA__", _js(data))
            .replace("__KEY__", _js(api_key or "")))


def write(places: list[Place], title: str, api_key: str | None, out: Path = DEFAULT_OUT,
          center: dict | None = None, note: str = "") -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(places, title, api_key, center, note))
    return out
