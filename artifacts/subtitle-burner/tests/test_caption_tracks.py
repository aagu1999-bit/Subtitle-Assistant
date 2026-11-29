"""remocn's caption family, driven by the words that were actually spoken.

Thirty-one caption styles from remocn, every one of them paging a timed
transcript. The app already has that transcript -- it is the same list
`build_ass` is handed -- so the only genuinely new thing is the bridge
between the two shapes, and the cost of rendering.

The cost is why this is opt-in rather than the default. The app's captions
are ASS burned by ffmpeg and effectively free; these are React rendered per
frame in a browser. Measured here: a 4.58s track took 58s, which is 0.42s a
frame, and `static/timeline.js` gives up at ten minutes. So there is a
ceiling, and it is enforced with a reason a person can act on rather than
by letting the render run until the browser stops waiting.

Three details in the bridge are load-bearing and each has a test:

  * a LEADING SPACE on every token after the first. remocn's caption-core
    finds word boundaries with /^\\s/, so without it a page renders as one
    run-on word -- which looks like a styling bug, not a data one.
  * timings rebased on the clip start, because the composition's frame 0 is
    the start of the clip and not of the video. Getting this wrong shows
    the wrong words rather than crashing.
  * timestampMs inside its own [startMs, endMs], because Remotion picks the
    active token with it.
"""
import importlib
import sys
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent
REMOTION = BURNER.parent / "remotion-overlays"
sys.path.insert(0, str(BURNER))
app = importlib.import_module("app")


def words(*pairs):
    return [{"word": w, "start": a, "end": b} for w, a, b in pairs]


SAMPLE = words(("I", 0.0, 0.3), ("built", 0.3, 0.8), ("this", 0.9, 1.2),
               ("here", 1.3, 1.7))


# ---- the bridge -------------------------------------------------------------

def test_every_token_after_the_first_carries_a_leading_space():
    """caption-core splits words on /^\\s/. Without it the page is one word."""
    caps = app._captions_from_words(SAMPLE)
    assert caps[0]["text"] == "I", "the first token must not be indented"
    assert [c["text"] for c in caps[1:]] == [" built", " this", " here"]


def test_a_timestamp_sits_inside_its_own_span():
    for c in app._captions_from_words(SAMPLE):
        assert c["startMs"] <= c["timestampMs"] <= c["endMs"], c


def test_timings_are_rebased_on_the_clip_start():
    """Frame 0 of the composition is the start of the clip, not the video."""
    caps = app._captions_from_words(SAMPLE, start_s=0.9, end_s=2.0)
    assert [c["text"] for c in caps] == ["this", " here"]
    assert caps[0]["startMs"] == 0, "the clip's first word did not land at 0"
    assert caps[1]["startMs"] == 400


def test_words_outside_the_clip_are_left_out():
    caps = app._captions_from_words(SAMPLE, start_s=1.25, end_s=2.0)
    assert [c["text"].strip() for c in caps] == ["here"]


def test_a_word_with_no_timing_is_not_a_caption():
    bad = SAMPLE + [{"word": "ghost", "start": None, "end": 3.0},
                    {"word": "also", "start": "x", "end": 3.0}]
    assert len(app._captions_from_words(bad)) == len(SAMPLE)


def test_blank_words_are_dropped():
    assert len(app._captions_from_words(SAMPLE + words(("   ", 2.0, 2.1)))) == 4


def test_an_out_of_order_transcript_is_sorted():
    """caption-core binary-searches page starts; out of order it shows
    nothing rather than raising, which is the worst kind of failure."""
    caps = app._captions_from_words(words(("c", 2.0, 2.3), ("a", 0.0, 0.4),
                                          ("b", 1.0, 1.4)))
    assert [c["text"] for c in caps] == ["a", " b", " c"]
    assert [c["startMs"] for c in caps] == sorted(c["startMs"] for c in caps)


@pytest.mark.parametrize("junk", [[], None, ["x", 5], [{"nope": 1}]])
def test_junk_produces_an_empty_track_not_a_crash(junk):
    assert app._captions_from_words(junk) == []


def test_a_runaway_transcript_is_capped():
    many = words(*[(f"w{i}", i * 0.3, i * 0.3 + 0.25) for i in range(6000)])
    assert len(app._captions_from_words(many)) == app.CAPTION_WORD_CAP


# ---- the registry -----------------------------------------------------------

def test_every_style_in_the_registry_exists_in_the_manifest():
    """A style the picker offers and the bundle cannot resolve renders as
    plain subtitles -- silently the wrong look."""
    manifest = (REMOTION / "src" / "looks" / "caption-styles.ts").read_text(encoding="utf-8")
    missing = [s["id"] for s in app.CAPTION_TRACK_STYLES
               if f'"{s["id"]}":' not in manifest]
    assert not missing, f"offered but not in the manifest: {missing}"


def test_every_manifest_style_is_offered():
    """The other direction: a vendored style nobody can pick is dead code."""
    manifest = (REMOTION / "src" / "looks" / "caption-styles.ts").read_text(encoding="utf-8")
    import re
    ids = set(re.findall(r'^\s*"([a-z-]+)":\s*Caption', manifest, re.M))
    assert ids - set(app.CAPTION_TRACK_IDS) == set(), "vendored but unreachable"
    assert len(app.CAPTION_TRACK_IDS) == 31


def test_an_unknown_style_is_refused_rather_than_guessed(monkeypatch):
    monkeypatch.setattr(app, "_render_remotion_webm", lambda *a, **k: None)
    with pytest.raises(ValueError, match="unknown caption style"):
        app._make_caption_track("no-such-style", SAMPLE)


# ---- the ceiling ------------------------------------------------------------

def test_a_long_clip_is_refused_with_a_reason_a_person_can_act_on(monkeypatch):
    monkeypatch.setattr(app, "_remotion_status", lambda: {"ok": True, "missing": []})
    st = app._caption_track_status(app.CAPTION_TRACK_MAX_SECONDS + 30)
    assert st["ok"] is False
    low = st["reason"].lower()
    assert "seconds" in low and "captions" in low
    for jargon in ("unavailable", "composition", "remotion", "webm", "render failed"):
        assert jargon not in low, f"the reason says {jargon!r}"


def test_a_short_clip_is_allowed_and_carries_an_estimate(monkeypatch):
    monkeypatch.setattr(app, "_remotion_status", lambda: {"ok": True, "missing": []})
    st = app._caption_track_status(20)
    assert st["ok"] is True and st["estimate_seconds"] > 0
    assert len(st["styles"]) == 31


def test_the_ceiling_leaves_the_client_real_headroom():
    """static/timeline.js gives up at ten minutes. The first ceiling tried
    was 40s, which estimates at exactly 600s -- a render the browser
    abandons at the last moment, after eight minutes of waiting. Landing on
    the limit is not inside it."""
    worst = app._caption_track_estimate(app.CAPTION_TRACK_MAX_SECONDS)
    limit = app.CAPTION_TRACK_CLIENT_LIMIT_SECONDS
    assert worst <= limit * 0.8, (
        f"a longest-allowed clip estimates {worst}s against a {limit}s limit")


def test_the_client_limit_matches_what_the_browser_actually_does():
    """The constant is only useful if it tracks the real one."""
    js = (BURNER / "static" / "timeline.js").read_text(encoding="utf-8")
    assert "10 * 60 * 1000" in js, (
        "awaitCoEditorResult no longer gives up at ten minutes; "
        "CAPTION_TRACK_CLIENT_LIMIT_SECONDS is now wrong")
    assert app.CAPTION_TRACK_CLIENT_LIMIT_SECONDS == 600


def test_the_render_refuses_a_clip_over_the_ceiling(monkeypatch):
    monkeypatch.setattr(app, "_remotion_status", lambda: {"ok": True, "missing": []})
    called = []
    monkeypatch.setattr(app, "_render_remotion_webm",
                        lambda *a, **k: called.append(a))
    long_words = words(*[(f"w{i}", i, i + 0.8)
                         for i in range(int(app.CAPTION_TRACK_MAX_SECONDS) + 20)])
    with pytest.raises(ValueError):
        app._make_caption_track("karaoke", long_words)
    assert not called, "it started rendering a clip it should have refused"


def test_a_clip_with_no_words_is_refused(monkeypatch):
    monkeypatch.setattr(app, "_render_remotion_webm",
                        lambda *a, **k: pytest.fail("rendered an empty track"))
    with pytest.raises(ValueError, match="no words"):
        app._make_caption_track("karaoke", [])


# ---- the capability endpoint ------------------------------------------------

def test_the_endpoint_answers_before_anyone_starts_a_render(monkeypatch):
    monkeypatch.setattr(app, "_remotion_status", lambda: {"ok": True, "missing": []})
    c = app.app.test_client()
    ok = c.get("/can/caption-track?seconds=20").get_json()
    assert ok["ok"] is True and len(ok["styles"]) == 31
    no = c.get("/can/caption-track?seconds=600").get_json()
    assert no["ok"] is False and no["reason"]


def test_the_endpoint_says_what_is_missing_rather_than_unavailable(monkeypatch):
    monkeypatch.setattr(app, "_remotion_status",
                        lambda: {"ok": False, "missing": ["the Chrome headless shell"]})
    d = app.app.test_client().get("/can/caption-track").get_json()
    assert d["ok"] is False
    assert "Chrome headless shell" in " ".join(d["detail"])


def test_a_nonsense_length_does_not_500(monkeypatch):
    monkeypatch.setattr(app, "_remotion_status", lambda: {"ok": True, "missing": []})
    r = app.app.test_client().get("/can/caption-track?seconds=banana")
    assert r.status_code == 200


# ---- provenance -------------------------------------------------------------

def test_a_recorded_remocn_link_names_a_component_that_exists():
    """Only deliberate matches are recorded. A fuzzy search pairs
    'Lightning' with 'UI Dropdown Menu Item', which is why the ones written
    down have to be real."""
    import ast
    src = (BURNER / "app.py").read_text(encoding="utf-8")
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Assign) and any(
                getattr(t, "id", None) == "REMOTION_RECIPES" for t in n.targets):
            recs = ast.literal_eval(n.value)
    linked = {r["id"]: r["remocn"] for r in recs if r.get("remocn")}
    assert linked, "no remocn correspondences recorded at all"
    assert linked["XFollowCard"] == "x-follow-card"
    for look, name in linked.items():
        links = app.remocn_links(name)
        assert links["install"] == f"@remocn/{name}"
        assert links["source"].endswith(f"/registry/remocn/{name}/index.tsx")
        assert links["docs_verified"] is False, (
            "the docs path is remocn's convention and was never checked from "
            "here -- remocn.dev is blocked and the public repo has no docs")


def test_links_are_not_claimed_for_looks_that_have_no_counterpart():
    """The in-house `bits` looks share no code with anything. Recording a
    best-guess link for them would be a false citation."""
    import ast
    src = (BURNER / "app.py").read_text(encoding="utf-8")
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Assign) and any(
                getattr(t, "id", None) == "REMOTION_RECIPES" for t in n.targets):
            recs = ast.literal_eval(n.value)
    linked = {r["id"] for r in recs if r.get("remocn")}
    for invented in ("Lightning", "Galaxy", "Plasma", "Silk", "Aurora",
                     "HoloCard", "BounceCards"):
        assert invented not in linked, f"{invented} has no real remocn counterpart"


# ---- the picker -------------------------------------------------------------

def _caption_group(monkeypatch, ok=True, missing=()):
    monkeypatch.setattr(app, "_remotion_status",
                        lambda: {"ok": ok, "missing": list(missing)})
    cat = app._co_editor_looks_catalog()
    return next(g for g in cat["groups"] if g["id"] == "captions")


def test_every_style_is_offered_in_the_picker(monkeypatch):
    g = _caption_group(monkeypatch)
    assert len(g["items"]) == 31
    assert {i["id"] for i in g["items"]} == set(app.CAPTION_TRACK_IDS)


def test_caption_styles_are_not_animation_targets(monkeypatch):
    """A look is a few seconds dropped at a point and add_animation asks for
    one. A track spans the clip. If a style leaked into REMOTION_RECIPES the
    model could request a whole caption track as a three-second animation."""
    recipe_ids = {r["id"] for r in app.REMOTION_RECIPES}
    assert not (set(app.CAPTION_TRACK_IDS) & recipe_ids)
    g = _caption_group(monkeypatch)
    assert all(i.get("caption_track") for i in g["items"])
    assert all(i["engine"] == "captions" for i in g["items"])


def test_the_picker_says_the_ceiling_when_it_can_render(monkeypatch):
    g = _caption_group(monkeypatch, ok=True)
    assert g["reachable"] is True
    assert f"{app.CAPTION_TRACK_MAX_SECONDS:.0f}s" in g["hint"]
    assert "default" in g["hint"].lower(), "it must say the normal captions stay"


def test_the_picker_says_why_when_it_cannot(monkeypatch):
    g = _caption_group(monkeypatch, ok=False, missing=["the Chrome headless shell"])
    assert g["reachable"] is False
    assert "NOT AVAILABLE" in g["hint"]
    assert all(not i["wired"] for i in g["items"])


# ---- posters ----------------------------------------------------------------

def test_a_caption_poster_is_warmed_with_a_transcript():
    """Warmed with no words a caption style draws an empty frame: correct,
    and useless as a thumbnail."""
    recs = app._caption_poster_recipes()
    assert len(recs) == 31
    for r in recs:
        assert r["composition"] == "CaptionTrack"
        assert r["preview"]["captions"], f"{r['id']} would warm with no words"
        assert r["preview"]["style"] == r["id"]


def test_the_styles_with_extras_get_them_in_the_preview():
    by = {r["id"]: r for r in app._caption_poster_recipes()}
    assert by["marker"]["preview"].get("keywords")
    assert by["stamp"]["preview"].get("keywords")
    assert by["emoji"]["preview"].get("emoji")
    assert "keywords" not in by["karaoke"]["preview"], "an extra nobody reads"


def test_the_warm_renders_the_composition_not_the_style_id(monkeypatch, tmp_path):
    """The style id is 'karaoke'; the composition is 'CaptionTrack'. Passing
    the id would ask Remotion for a composition that does not exist."""
    seen = []

    def fake_render(comp, props, out, *, frame=0, **k):
        seen.append(comp)
        from PIL import Image
        Image.new("RGBA", (16, 28), (255, 255, 255, 255)).save(out, "PNG")

    monkeypatch.setattr(app, "POSTER_DIR", tmp_path)
    monkeypatch.setattr(app, "_render_remotion_still", fake_render)
    rec = app._caption_poster_recipes()[0]
    assert app._warm_look_poster(rec) == "ok"
    assert set(seen) == {"CaptionTrack"}, seen


def test_the_preview_props_actually_reach_the_render(monkeypatch, tmp_path):
    got = {}

    def fake_render(comp, props, out, *, frame=0, **k):
        got.update(props)
        from PIL import Image
        Image.new("RGBA", (16, 28), (255, 255, 255, 255)).save(out, "PNG")

    monkeypatch.setattr(app, "POSTER_DIR", tmp_path)
    monkeypatch.setattr(app, "_render_remotion_still", fake_render)
    rec = next(r for r in app._caption_poster_recipes() if r["id"] == "marker")
    app._warm_look_poster(rec)
    assert got.get("style") == "marker"
    assert got.get("captions"), "the poster would have been an empty frame"
    assert got.get("keywords")


def test_a_caption_poster_is_written_under_its_own_engine(monkeypatch, tmp_path):
    """Caption ids ('karaoke') and look ids live in one directory. The warm
    has to use the recipe's engine, not assume 'remotion', or the day a look
    is called 'karaoke' one poster silently overwrites the other."""
    def fake_render(comp, props, out, *, frame=0, **k):
        from PIL import Image
        Image.new("RGBA", (16, 28), (255, 255, 255, 255)).save(out, "PNG")

    monkeypatch.setattr(app, "POSTER_DIR", tmp_path)
    monkeypatch.setattr(app, "_render_remotion_still", fake_render)
    rec = next(r for r in app._caption_poster_recipes() if r["id"] == "karaoke")
    assert app._warm_look_poster(rec) == "ok"
    written = [f.name for f in tmp_path.iterdir()]
    assert written == ["captions-karaoke.still.png"], written
    assert app._look_still_path("captions", rec) != app._look_still_path(
        "remotion", {"id": "karaoke"})


# ---- picking one ------------------------------------------------------------

TL = {"canvas": "9x16", "tracks": {"main": [{"id": "m1", "in": 0, "out": 8}],
      "overlay": [], "text": [], "music": [], "effects": []}}


@pytest.fixture()
def job(monkeypatch):
    """A job with a short transcript, and no real rendering."""
    store = {"j": {"words": [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.36}
                             for i, w in enumerate("ship it on friday".split())]}}
    monkeypatch.setattr(app, "jobs", store)
    monkeypatch.setattr(app, "_remotion_status", lambda: {"ok": True, "missing": []})
    monkeypatch.setattr(app, "_render_remotion_webm", lambda *a, **k: None)
    monkeypatch.setattr(app, "_write_asset_meta", lambda *a, **k: None)
    return store


def test_a_caption_style_is_recognised_as_a_track_not_a_look():
    """The look library matches on longest token. Without the caption check
    running first, "/captions-karaoke" could resolve to a caption LOOK and
    place a three-second overlay instead of a track across the clip."""
    p = app._parse_slash_look("/captions-karaoke")
    assert p["kind"] == "caption_track" and p["style"] == "karaoke"
    assert app._parse_slash_look("/captions-split-flap")["style"] == "split-flap"


def test_an_unknown_caption_style_is_not_silently_resolved():
    assert app._parse_slash_look("/captions-nope")["kind"] == "unknown"


def test_the_ordinary_looks_still_resolve():
    """The caption branch must not shadow the library."""
    p = app._parse_slash_look("/lower third")
    assert p["kind"] == "look" and p["rec"]["id"] == "NameLowerThird"


def test_picking_one_places_a_full_frame_overlay(job, monkeypatch):
    monkeypatch.setattr(app, "_make_caption_track", lambda *a, **k: {
        "asset_id": "a1", "kind": "video", "duration": 1.9,
        "style": "karaoke", "label": "Karaoke fill", "words": 4,
        "device": {"kind": "captions", "engine": "remotion", "style": "karaoke"}})
    r = app._slash_co_editor_turn("/captions-karaoke", TL, {"job_id": "j"})
    clip = r["ops"][0]["clip"]
    assert r["ops"][0]["op"] == "add_animation"
    assert (clip["x"], clip["y"], clip["w"], clip["h"]) == (0, 0, 1, 1), \
        "a caption track has to cover the frame; the composition places the words"
    assert clip["start"] == 0.0, "a track starts where the clip does"
    assert clip["device"]["kind"] == "captions"


def test_it_says_the_normal_captions_are_untouched(job, monkeypatch):
    monkeypatch.setattr(app, "_make_caption_track", lambda *a, **k: {
        "asset_id": "a1", "kind": "video", "duration": 1.9, "style": "karaoke",
        "label": "Karaoke fill", "words": 4, "device": {"kind": "captions"}})
    msg = app._slash_co_editor_turn("/captions-karaoke", TL, {"job_id": "j"})["message"]
    assert "untouched" in msg.lower()


def test_no_transcript_is_explained_rather_than_rendered(job, monkeypatch):
    job["j"]["words"] = []
    monkeypatch.setattr(app, "_make_caption_track",
                        lambda *a, **k: pytest.fail("rendered without words"))
    msg = app._slash_co_editor_turn("/captions-karaoke", TL, {"job_id": "j"})["message"]
    assert "transcript" in msg.lower()


def test_an_over_length_clip_is_refused_before_rendering(job, monkeypatch):
    job["j"]["words"] = [{"word": "w", "start": i, "end": i + 0.5}
                         for i in range(int(app.CAPTION_TRACK_MAX_SECONDS) + 60)]
    monkeypatch.setattr(app, "_make_caption_track",
                        lambda *a, **k: pytest.fail("started a render it cannot finish"))
    r = app._slash_co_editor_turn("/captions-karaoke", TL, {"job_id": "j"})
    assert r["ops"] == [] and "seconds" in r["message"].lower()


def test_a_render_failure_is_a_message_not_a_traceback(job, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("chrome exited 1")
    monkeypatch.setattr(app, "_make_caption_track", boom)
    r = app._slash_co_editor_turn("/captions-karaoke", TL, {"job_id": "j"})
    assert r["ops"] == [] and "could not be made" in r["message"]
