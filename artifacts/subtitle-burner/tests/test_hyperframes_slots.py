"""Your words in a Hyperframes graphic, instead of the sample's.

Every lower third rendered "Dr. Maya Chen, Host · Neuroscientist", every
follow card "HeyGen, 47.5K followers": the registry's demo content, fixed
in the HTML, with nothing able to change it. These pin the rewriting, and
-- against the real composition files -- that every place it points at is
still there.
"""
import json
import re
import sys
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BURNER))

import hyperframes_slots as hs  # noqa: E402

HF = BURNER.parent / "hyperframes-overlays"
STUDIO = BURNER / "static" / "studio.js"


def _targets() -> dict:
    items = json.loads((HF / "hyperframes.json").read_text(encoding="utf-8"))["registryItems"]
    return {it["name"]: it["target"] for it in items}


def _page(name: str) -> str:
    return (HF / _targets()[name]).read_text(encoding="utf-8")


# ---- against the real files -------------------------------------------------

@pytest.mark.parametrize("name", sorted(hs.LOOKS))
def test_every_place_it_points_at_exists(name):
    """A registry update that renames an element fails here, not on screen."""
    assert name in _targets(), f"{name} is not an installed composition"
    assert hs.check(_page(name), name) == []


def test_every_overlay_is_covered():
    """Only the captions are left alone: they play a transcript-shaped sample."""
    left_out = sorted(n for n in _targets()
                      if n not in hs.LOOKS and not n.startswith("caption-"))
    assert left_out == [], f"overlays still drawing their sample: {left_out}"


@pytest.mark.parametrize("name,stage", [
    ("hw-arrow", "hw-ar-scene"), ("hw-box-label", "hw-bx-scene"),
    ("hw-callout-circle", "hw-co-scene")])
def test_the_demo_backdrop_never_reaches_the_video(name, stage):
    """These ship as a self-preview: the drawing on a full-frame gradient.
    As an overlay that gradient covered the whole clip."""
    marker = f'<div id="{stage}"'
    assert marker in _page(name), "the stage moved; this checks nothing"
    for values in ({}, {"label": "this one"}):
        page, _ = hs.apply(_page(name), name, values)
        assert marker not in page
        assert "point at things" not in page and ">subject<" not in page


@pytest.mark.parametrize("name,sample", [
    ("lt-clean-bar", "Dr. Maya Chen"), ("lt-clean-bar", "Neuroscientist"),
    ("lt-neon-border", "Dr. Maya Chen"), ("lt-bold-block", "Maya Chen"),
    ("instagram-follow", "HeyGen"), ("instagram-follow", "47.5K followers"),
    ("tiktok-follow", "1,999 followers"), ("yt-lower-third", "82.2K subscribers"),
    ("x-post", "Prompt to replace this text"), ("x-post", "10.9K"),
    ("x-post", "#YourHashtag"), ("x-post", "11.0K"),
    ("reddit-post", "u/placeholder_user"), ("reddit-post", "4.3k"), ("reddit-post", "328"),
    ("macos-notification", "HF\n"),
    ("macos-notification", "Prompt to replace this title"),
    ("spotify-card", "HeyGen"), ("lower-third-bild", "BILD EXKLUSIV"),
    ("yt-comment-card", "@pixelwaves"), ("news-ticker", "Rendering queues"),
    ("hw-title", "shine like the star you are"), ("camcorder-hud", "JAN 01 2000"),
])
def test_the_sample_is_gone_once_anything_is_typed(name, sample):
    first = next(iter(hs.LOOKS[name]["fields"]))
    spec = hs.LOOKS[name]["fields"][first]
    value = ([{"username": "@me", "text": "hello"}] if spec["type"] == "rows"
             else ["one"] if spec["type"] == "lines" else "Mine")
    assert sample in _page(name), "the sample moved; this test is checking nothing"
    page, _ = hs.apply(_page(name), name, {first: value})
    assert sample not in page


def test_a_lower_third_draws_what_was_typed():
    page, _ = hs.apply(_page("lt-clean-bar"), "lt-clean-bar",
                       {"name": "Ada Onyekaba", "role": "Founder"})
    assert '<div id="lt-name" class="lt-name">Ada Onyekaba</div>' in page
    assert '<div id="lt-role" class="lt-role">Founder</div>' in page


def test_a_field_left_out_is_empty_not_the_sample_and_not_a_placeholder():
    page, _ = hs.apply(_page("lt-clean-bar"), "lt-clean-bar", {"name": "Ada Onyekaba"})
    assert '<div id="lt-role" class="lt-role"></div>' in page
    assert "Your role" not in page


def test_nothing_typed_looks_unfilled_rather_than_like_someone_else():
    page, _ = hs.apply(_page("lt-clean-bar"), "lt-clean-bar", {})
    assert ">Your name<" in page and ">Your role<" in page
    assert "Maya" not in page


@pytest.mark.parametrize("name,field", [
    ("instagram-follow", "name"), ("tiktok-follow", "name"), ("yt-lower-third", "channel")])
def test_the_profile_circle_is_not_the_registrys_own_logo(name, field):
    """assets/avatar.jpg is the component maker's logo. It was being drawn
    on a follow card carrying somebody else's name."""
    assert 'src="assets/avatar.jpg"' in _page(name), "the sample moved; this checks nothing"
    page, _ = hs.apply(_page(name), name, {field: "onyx tennis"})
    assert "avatar.jpg" not in page
    img = re.search(r'<img\b[^>]*class="avatar"[^>]*>', page).group(0)
    assert 'src="data:image/svg+xml' in img and "%3EO%3C" in img, "no initial in the circle"
    assert 'alt=""' in img
    blank, _ = hs.apply(_page(name), name, {})
    assert "avatar.jpg" not in blank


def test_a_count_is_never_made_up():
    """No ghost on a number: an unfilled card shows no follower count."""
    page, _ = hs.apply(_page("instagram-follow"), "instagram-follow", {})
    assert '<div class="follower-count"></div>' in page
    for name, look in hs.LOOKS.items():
        for key, spec in look["fields"].items():
            if key in ("followers", "subscribers", "likes", "views", "replies",
                       "reposts", "votes", "time", "date"):
                assert not spec.get("ghost"), f"{name}.{key} has a made-up placeholder"


def test_typed_text_cannot_break_out_of_the_page():
    nasty = 'A</div><script>alert(1)</script> & "B" \'C\''
    page, _ = hs.apply(_page("lt-clean-bar"), "lt-clean-bar", {"name": nasty})
    assert "<script>alert(1)</script>" not in page
    assert "A&lt;/div&gt;&lt;script&gt;alert(1)&lt;/script&gt; &amp;" in page
    page, _ = hs.apply(_page("hw-title"), "hw-title", {"text": nasty})
    assert "</script> &" not in page and "\\u003c/script>" in page
    page, variables = hs.apply(_page("lower-third-bild"), "lower-third-bild",
                               {"headline": "it's <b>"})
    assert "it's <b>" not in page, "a quote or a tag reached an attribute unescaped"
    assert variables["TXT_MAIN_1_Line"] == "it's <b>"


def test_the_app_icon_carries_the_apps_letters_not_the_registrys():
    page, _ = hs.apply(_page("macos-notification"), "macos-notification", {"app": "EO Run Club"})
    assert re.search(r">\s*ER\s*</text>", page)
    blank, _ = hs.apply(_page("macos-notification"), "macos-notification", {})
    assert re.search(r">\s*</text>", blank), "an unfilled notification still shows letters"


def test_a_composition_that_reads_variables_gets_them():
    _, variables = hs.apply(_page("lt-neon-border"), "lt-neon-border",
                            {"name": "Ada", "role": "Founder"})
    assert variables == {"name": "Ada", "role": "Founder"}


def test_the_post_replaces_the_sample_hashtag_too():
    page, _ = hs.apply(_page("x-post"), "x-post", {"body": "Three clubs worth joining."})
    assert ">Three clubs worth joining.</div>" in page and "hashtag\">" not in page


def test_comments_are_rebuilt_from_rows():
    page, _ = hs.apply(_page("yt-comment-card"), "yt-comment-card", {"comments": [
        {"username": "@jerseygirl", "text": "Club 111 is underrated", "likes": 31}]})
    assert '"username": "@jerseygirl"' in page and '"initials": "JE"' in page
    assert '"likes": 31' in page and "@framerate" not in page


def test_the_ticker_carries_only_the_lines_given():
    page, _ = hs.apply(_page("news-ticker"), "news-ticker",
                       {"headline": "Clubs are back", "items": ["One", "Two"]})
    assert page.count('<span class="nt-separator"></span>One</span>') == 2
    assert "nt-metric\">" not in page


def test_an_empty_clock_does_not_leave_its_pill_behind():
    page, _ = hs.apply(_page("news-ticker"), "news-ticker", {"headline": "Clubs are back"})
    assert "#nt-time { display: none !important; }" in page
    timed, _ = hs.apply(_page("news-ticker"), "news-ticker",
                        {"headline": "Clubs are back", "time": "09:41"})
    assert "display: none !important" not in timed and ">09:41</div>" in timed


def test_an_unknown_composition_is_left_alone():
    assert hs.apply("<p>x</p>", "not-a-look", {"name": "A"}) == ("<p>x</p>", {})


def test_the_gate_never_sees_where_things_are():
    for name in hs.LOOKS:
        for spec in hs.fields_for(name).values():
            assert not {"at", "ghost", "hide_empty"} & set(spec)


# ---- the app ----------------------------------------------------------------

@pytest.fixture
def client(app_mod):
    return app_mod.app.test_client()


@pytest.fixture
def stub_hf(app_mod, monkeypatch, tmp_path):
    """Record what would be rendered instead of running the renderer."""
    seen = {}

    def fake(composition_file, props, out_path):
        seen["file"] = composition_file
        seen["props"] = dict(props)
        seen["page"] = (app_mod.HYPERFRAMES_DIR / composition_file).read_text(encoding="utf-8")
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_bytes(b"\0" * 400)

    monkeypatch.setattr(app_mod, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "ASSET_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "_render_hyperframes_webm", fake)
    monkeypatch.setattr(app_mod, "_hyperframes_ready", lambda: True)
    monkeypatch.setattr(app_mod, "_write_asset_meta", lambda *a, **k: None)
    return seen


def test_the_recipes_declare_what_they_take(app_mod):
    by = {r["id"]: r for r in app_mod._hyperframes_recipes()}
    assert list(by["LtCleanBar"]["fields"]) == ["name", "role"]
    assert by["LtCleanBar"]["slots"] == "lt-clean-bar"
    assert "fields" not in by["CaptionHighlight"]
    assert "LtCleanBar: " in app_mod._look_fields_prompt(), (
        "the model is still not told these looks take a name")


def test_fields_answers_for_a_hyperframes_look(client):
    d = client.get("/looks/fields?engine=hyperframes&id=LtCleanBar").get_json()
    assert d["engine"] == "hyperframes" and d["editable"] is True
    assert d["title"] == "Lower third: clean bar"
    assert [f["name"] for f in d["list"]] == ["name", "role"]
    assert all(f["label"] and f["hint"] for f in d["list"])
    cap = client.get("/looks/fields?engine=hyperframes&id=CaptionHighlight").get_json()
    assert cap["editable"] is False and "sample sentence" in cap["about"]
    assert client.get("/looks/fields?engine=hyperframes&id=Nope").status_code == 404


def test_render_puts_the_typed_words_in_the_page_that_is_rendered(client, stub_hf, app_mod):
    folder = app_mod.HYPERFRAMES_DIR / "compositions"
    before = set(folder.glob("slotted-*"))
    r = client.post("/looks/render", json={
        "engine": "hyperframes", "look_id": "LtCleanBar",
        "content": {"name": "Ada Onyekaba", "role": "Founder", "evil": "x"}})
    d = r.get_json()
    assert r.status_code == 200, d
    assert ">Ada Onyekaba</div>" in stub_hf["page"] and "Maya" not in stub_hf["page"]
    assert stub_hf["file"] != "compositions/lt-clean-bar.html", "the registry file was rendered"
    assert Path(stub_hf["file"]).name.startswith("slotted-"), (
        "a dot-file is refused by the renderer as a private project file")
    dev = d["device"]
    assert dev["engine"] == "hyperframes" and dev["look_id"] == "LtCleanBar"
    assert dev["content"] == {"name": "Ada Onyekaba", "role": "Founder"}
    left = sorted(set(folder.glob("slotted-*")) - before)
    assert not left, f"the rewritten copy was left in the project: {left}"
    registry = (app_mod.HYPERFRAMES_DIR / "compositions/lt-clean-bar.html").read_text()
    assert "Dr. Maya Chen" in registry, "the vendored file itself was edited"


def test_a_quoted_phrase_is_the_first_thing_it_says(app_mod, stub_hf):
    rec = next(r for r in app_mod._hyperframes_recipes() if r["id"] == "LtCleanBar")
    info = app_mod._make_hyperframes_look(rec, 'lt clean bar "Ada Onyekaba"', {}, None)
    assert info["device"]["content"] == {"name": "Ada Onyekaba"}
    assert ">Ada Onyekaba</div>" in stub_hf["page"]


def test_a_look_with_no_slots_renders_its_own_file(app_mod, stub_hf):
    rec = next(r for r in app_mod._hyperframes_recipes() if r["id"] == "CaptionHighlight")
    app_mod._make_hyperframes_look(rec, "caption highlight", {}, None)
    assert stub_hf["file"] == rec["file"]


def test_the_arrow_has_nothing_to_type_but_still_loses_its_backdrop(app_mod, stub_hf, client):
    rec = next(r for r in app_mod._hyperframes_recipes() if r["id"] == "HwArrow")
    assert "fields" not in rec and rec["slots"] == "hw-arrow"
    app_mod._make_hyperframes_look(rec, 'hw arrow "ignored"', {}, None)
    assert "hw-ar-scene\"" not in stub_hf["page"]
    assert client.get("/looks/fields?engine=hyperframes&id=HwArrow").get_json()["editable"] is False


def test_render_refuses_what_it_cannot_do(client, stub_hf, app_mod, monkeypatch):
    assert client.post("/looks/render", json={
        "engine": "hyperframes", "look_id": "CaptionHighlight", "content": {}}).status_code == 400
    monkeypatch.setattr(app_mod, "_hyperframes_ready", lambda: False)
    assert client.post("/looks/render", json={
        "engine": "hyperframes", "look_id": "LtCleanBar", "content": {"name": "A"}}).status_code == 503


# ---- the panel --------------------------------------------------------------

def test_a_hyperframes_graphic_opens_the_settings_panel_not_the_redo_box():
    """It is `kind === "animation"` too, and Redo there replaced the lower
    third with an improvised drawing of one."""
    js = STUDIO.read_text(encoding="utf-8")
    typed = js.index('c.device.engine === "hyperframes" && (c.device.look_id || c.device.composition)')
    prose = js.index('if (c.device.kind === "animation") {')
    assert typed < prose
    assert "/looks/fields?engine=hyperframes&id=" in js
    body = js[js.index("async function renderRemotionLookProps("):js.index("function previewUrl(")]
    assert "engine," in body, "Apply does not say which engine the look belongs to"


def test_the_older_panels_use_the_same_layout():
    js = STUDIO.read_text(encoding="utf-8")
    tail = js[js.index("const describedPanel = () => {"):js.index("// Dirty segments")]
    assert 'class="tl-prop"' not in tail, "a graphic panel is still built the old way"
    assert "Custom animation" in tail and "lookHead({ title: meta.label" in tail
