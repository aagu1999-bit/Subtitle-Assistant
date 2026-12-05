"""Seeing the edit before it exists.

An edit could only be judged after it was built onto the timeline, and a
graphic only after a full render -- 25s for a short text look, 48s for a
lower third, eight minutes for the follow card. So "do you want it to
look like this?" was never asked; the answer arrived in a finished file.

A still is ~4s, so the strip takes the REAL frame from the footage at the
moment a graphic would land and lays that graphic's still over it. The
whole value is that it cannot flatter: it builds its description exactly
the way `_build_ai_edit_timeline` does and resolves it through the same
`_match_named_look`, so whatever it shows is what the build will do.

It earned that within minutes of existing -- see
test_the_strip_shows_what_the_build_would_really_draw.
"""
import re
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent


@pytest.fixture
def spoken():
    line = ("So here is the thing nobody tells you. We grew forty percent in a "
            "single year. The old way costs three times as much as the new way. "
            "There are three things that actually changed everything for us.")
    words, t = [], 0.4
    for w in line.split():
        words.append({"word": w, "start": round(t, 2), "end": round(t + 0.32, 2)})
        t += 0.36
    return words


@pytest.fixture
def previewable(app_mod, spoken, clip, monkeypatch, tmp_path):
    monkeypatch.setattr(app_mod, "UPLOAD_DIR", tmp_path)
    jid = "previewjob"
    (tmp_path / f"{jid}.mp4").write_bytes(clip.read_bytes())
    app_mod.jobs[jid] = {"filename": f"{jid}.mp4", "status": "done", "words": spoken}
    yield jid
    app_mod.jobs.pop(jid, None)


# ---- it must not flatter ----------------------------------------------------

def test_the_strip_describes_a_look_exactly_as_the_build_does(app_mod):
    """One divergence here and the preview becomes a lie.

    The builder composes `f'{phrase} "{text}"'` and hands it to
    _make_animation. The strip has to compose the same string, or the two
    can resolve to different looks and the picture you approved is not
    the picture you get.
    """
    src = (BURNER / "app.py").read_text(encoding="utf-8")
    build = src[src.index('elif tr.startswith("look:"):'):]
    build = build[:build.index("elif tr.startswith(\"device:\")")]
    strip = src[src.index("def _edit_preview_strip("):]
    strip = strip[:strip.index("\n@app.route")] if "\n@app.route" in strip else strip
    probe = 'desc = f\'{phrase} "{text}"\' if text else phrase'
    assert probe in build, "the builder's description changed; update this test"
    assert probe in strip, (
        "the preview composes its description differently from the builder, "
        "so the two can resolve to different looks")


def test_the_strip_resolves_through_the_same_matcher(app_mod):
    src = (BURNER / "app.py").read_text(encoding="utf-8")
    fn = src[src.index("def _preview_graphic_still("):]
    fn = fn[:fn.index("\ndef ")]
    assert "_match_named_look(" in fn, (
        "the preview picks its look some other way than the build does")


def test_the_strip_shows_what_the_build_would_really_draw(app_mod):
    """The bug this found on its first run, pinned so it cannot come back
    silently.

    The planner chooses the words for a look -- `_look_text` turns a span
    into "Here Nobody" for a lower third. The builder then drops them: it
    puts the phrase in a PROSE description, and a recipe with `fields`
    (rather than `props: "text"`) never reads prose. So NameLowerThird
    renders its own default, "Alex Morgan", and the planner's choice is
    discarded.

    This test documents the seam. When the words are finally threaded
    through, it fails and should be rewritten to assert they arrive.
    """
    engine, rec = app_mod._match_named_look('lower third "Here Nobody"')
    assert (engine, rec["id"]) == ("remotion", "NameLowerThird")
    props = app_mod._remotion_look_props(rec, 'lower third "Here Nobody"',
                                         {"canvas": "9x16"})
    assert props.get("personName") is None, (
        "the planner's words now reach a fields-based look -- good; rewrite "
        "this test to assert personName == 'Here Nobody'")
    assert rec.get("fields") and not rec.get("props"), (
        "NameLowerThird's shape changed; re-check whether prose reaches it")


# ---- what it draws, and what it only names ---------------------------------

def test_treatments_with_no_overlay_are_named_not_drawn(app_mod, previewable):
    """A punch zoom changes the picture but places nothing.

    Drawing an untouched frame and calling it a punch would be the exact
    dishonesty this is meant to remove, so those are listed under `also`.
    """
    pack = app_mod._resolve_style_pack("default")
    strip = app_mod._edit_preview_strip(previewable, 0.0, 18.0, pack, "med", limit=4)
    drawn = {s["treatment"] for s in strip["shots"]}
    named = {a["treatment"] for a in strip["also"]}
    assert not (drawn & named), "a treatment is both drawn and listed as skipped"
    for t in named:
        assert not t.startswith("look:"), f"{t} places an overlay and should be drawn"


def test_it_reports_how_much_it_did_not_show(app_mod, previewable):
    """A strip of three for an edit that plans twelve moves is a flattering
    picture of the edit, so the total is always carried.

    Counted independently from the plan, not compared against the strip's
    own shots -- `planned >= len(shots)` is satisfied by defining planned
    AS len(shots), which is exactly the flattery being guarded against.
    """
    pack = app_mod._resolve_style_pack("default")
    plan = app_mod._edit_plan_for(previewable, 0.0, 18.0, pack, "med")
    expected = sum(1 for r in (plan["structure"]["spans"])
                   if (r.get("treatment") or "none") != "none")
    assert expected > 0, "this fixture should plan something"
    strip = app_mod._edit_preview_strip(previewable, 0.0, 18.0, pack, "med", limit=2)
    assert strip["planned"] == expected, (
        f"the strip claims {strip['planned']} planned moves, the plan has "
        f"{expected} -- it is under-reporting what it did not show")
    assert "format" in strip and "pace" in strip


def test_every_shot_carries_why_it_is_there(app_mod, previewable):
    pack = dict(app_mod._resolve_style_pack("default"))
    pack["format"] = "interview"
    strip = app_mod._edit_preview_strip(previewable, 0.0, 18.0, pack, "med", limit=3)
    for s in strip["shots"]:
        assert s["role"], "a shot with no role cannot explain itself"
        assert Path(s["image"]).exists()
        assert s["at"] >= 0


def test_a_format_is_what_makes_named_looks_appear(app_mod, previewable):
    """Found while building this, and worth pinning.

    MOTION_PACKS -- the cadence, the only thing that places named looks --
    is reached only when a pack declares `format`. No pack does, so with
    the shipped packs the planner never emits a `look:` treatment at all.
    """
    plain = app_mod._resolve_style_pack("default")
    with_fmt = dict(plain, format="interview")
    a = app_mod._edit_preview_strip(previewable, 0.0, 18.0, plain, "med", limit=4)
    b = app_mod._edit_preview_strip(previewable, 0.0, 18.0, with_fmt, "med", limit=4)
    assert a["format"] is None and b["format"] == "interview"
    looks_without = [s for s in a["shots"] if str(s["treatment"]).startswith("look:")]
    assert not looks_without, (
        "a pack with no format now places named looks -- if formats were "
        "wired up, delete this test")
    # The format's one look in a clip this short is the lower third, and
    # that one is no longer the planner's to place: it used to carry the
    # first two words of the hook as a "name". Names now go up from the
    # people found in the words (type_profile.name_plates). So the engine
    # still reaches MOTION_PACKS, and the app keeps that treatment out.
    words = app_mod.jobs[previewable]["words"]
    engine = app_mod.edit_engine.plan_edit(words, 0.0, 18.0, "med", with_fmt)
    assert any(str(r["treatment"]).startswith("look:") for r in engine["structure"]["spans"]), (
        "declaring a format no longer reaches MOTION_PACKS")
    assert not any(s["treatment"] == "look:lower-third" for s in b["shots"]), (
        "the planner is inventing a name plate from the hook again")


# ---- the route --------------------------------------------------------------

def test_the_route_refuses_an_unknown_job(app_mod):
    c = app_mod.app.test_client()
    assert c.post("/edit-preview", json={"job_id": "nope"}).status_code == 404


def test_the_route_refuses_a_backwards_window(app_mod, previewable):
    c = app_mod.app.test_client()
    r = c.post("/edit-preview", json={"job_id": previewable,
                                      "start_time": 9, "end_time": 2})
    assert r.status_code == 400


def test_a_frame_cannot_be_fetched_from_outside_the_job(app_mod, previewable):
    """`n` is a name, never a path. Anything else is a way out of the folder."""
    c = app_mod.app.test_client()
    for bad in ("../../app.py", "/etc/passwd", "shot0.jpg/../../x", "notashot.jpg"):
        r = c.get("/edit-preview/shot", query_string={"job_id": previewable, "n": bad})
        assert r.status_code == 404, f"{bad!r} was not refused"


def test_the_shot_name_pattern_is_tight(app_mod):
    src = (BURNER / "app.py").read_text(encoding="utf-8")
    fn = src[src.index("def edit_preview_shot("):]
    fn = fn[:fn.index("\n@app.route")]
    assert re.search(r'fullmatch\(r"shot\\d\+\\\.jpg"', fn) or 'shot\\d+\\.jpg' in fn, (
        "the frame route no longer pins the filename shape")
