from hotelfinder import mapview
from hotelfinder.demo import load_demo_places
from hotelfinder.models import Place


def test_render_includes_places_and_key():
    html = mapview.render(load_demo_places(), "Harbor Point", "KEY123")
    assert "The Gull \\u0026 Lantern Inn" in html or "The Gull & Lantern Inn" in html
    assert '"KEY123"' in html
    assert "maps.googleapis.com/maps/api/js" in html


def test_render_cannot_break_out_of_script_tag():
    evil = Place(place_id="x", name="</script><script>alert(1)</script>", lat=1, lng=1)
    html = mapview.render([evil], "<b>t</b>", None)
    assert "</script><script>alert(1)" not in html
    assert "<title>&lt;b>t&lt;/b></title>" in html


def test_no_key_still_renders_list(tmp_path):
    out = mapview.write(load_demo_places(), "Demo", None, tmp_path / "m.html")
    assert '"places"' in out.read_text()
