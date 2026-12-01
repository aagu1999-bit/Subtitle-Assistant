"""Who decides a clip gets a split-screen reframe.

A render came back split-screen with nothing in the editor saying so.
The cause: "Podcast / Interview 9:16" is the one Edit pack carrying
`reframe.enabled`, `compute_reframe_plan` makes every segment
`mode: "split"`, and `_tl_plan_segments` swapped each clip's source for
a two-panel version. Choosing a CAPTION look changed the picture.

Worse, the control that looks like the off switch -- the inspector's
"📱 9:16 speaker reframe / Enable on this clip" -- wrote `c.reframe`,
and nothing in the codebase ever read it. Only `style.reframe` was
consulted, for every clip at once.

So the clip decides now, and the pack only supplies the default:

    None   the clip was never asked -> the pack decides, which is what
           every existing project relies on
    False  an answer, and obeyed
    True   an answer, and obeyed even when the pack says otherwise
"""
import json

import pytest


@pytest.fixture
def two_clips(app_mod, monkeypatch, tmp_path):
    """Two main clips off two source jobs, each with a reframe cache."""
    monkeypatch.setattr(app_mod, "UPLOAD_DIR", tmp_path)
    ids = []
    for n in ("a", "b"):
        sid = f"job_{n}"
        (tmp_path / f"{sid}.mp4").write_bytes(b"\0" * 2048)
        (tmp_path / f"{sid}_reframe.json").write_text(
            json.dumps({"diarization": []}), encoding="utf-8")
        app_mod.jobs[sid] = {"filename": f"{sid}.mp4", "status": "done"}
        ids.append(sid)
    yield ids
    for sid in ids:
        app_mod.jobs.pop(sid, None)


def _plan(app_mod, two_clips, style_on, clip_flags):
    """Plan both clips, never building anything, and report the source used."""
    tl = {
        "canvas": "9x16", "fps": 30, "fit": "cover", "bg": "#000000",
        "tracks": {"main": [], "overlay": [], "effects": [], "text": [], "music": []},
    }
    for sid, flag in zip(two_clips, clip_flags):
        clip = {"id": sid, "source_job_id": sid, "in": 0.0, "out": 2.0}
        if flag is not None:
            clip["reframe"] = {"enabled": flag}
        tl["tracks"]["main"].append(clip)
    style = {"reframe": {"enabled": style_on}}
    plan = app_mod._tl_plan_segments(tl, style, build_reframe=False)
    # One entry per main clip: was its source swapped for the reframed file?
    out = []
    for i, _sid in enumerate(two_clips):
        seg = next(s for s in plan if s.get("clip_index") == i)
        out.append(str(seg["src"]).endswith("_reframe.mp4"))
    return out


# ---- the clip is obeyed -----------------------------------------------------

def test_a_clip_that_says_no_is_not_reframed(app_mod, two_clips):
    """The headline. Today the tick does nothing; this is the proof."""
    got = _plan(app_mod, two_clips, style_on=True, clip_flags=[False, None])
    assert got == [False, True], (
        "unticking reframe on a clip must spare THAT clip while the rest of "
        "the project still splits")


def test_a_clip_that_says_yes_is_reframed_even_when_the_pack_says_no(app_mod, two_clips):
    got = _plan(app_mod, two_clips, style_on=False, clip_flags=[True, None])
    assert got == [True, False]


def test_an_unasked_clip_still_follows_the_pack(app_mod, two_clips):
    """Back-compatibility: every existing project has no `c.reframe` at all,
    and must render exactly as it did before this change."""
    assert _plan(app_mod, two_clips, style_on=True, clip_flags=[None, None]) == [True, True]
    assert _plan(app_mod, two_clips, style_on=False, clip_flags=[None, None]) == [False, False]


def test_each_clip_is_decided_on_its_own(app_mod, two_clips):
    assert _plan(app_mod, two_clips, style_on=True, clip_flags=[False, True]) == [False, True]
    assert _plan(app_mod, two_clips, style_on=False, clip_flags=[True, False]) == [True, False]


def test_false_is_not_confused_with_unset(app_mod, two_clips):
    """`None` and `False` are different answers, and `or {}` / truthiness
    would collapse them into one -- which is how the fallback goes wrong."""
    unset = _plan(app_mod, two_clips, style_on=True, clip_flags=[None, None])[0]
    refused = _plan(app_mod, two_clips, style_on=True, clip_flags=[False, None])[0]
    assert unset is True and refused is False


# ---- the UI cannot say "no camera FX" while a split is queued ---------------

def test_the_tooltip_mentions_the_reframe():
    from pathlib import Path
    js = (Path(__file__).resolve().parent.parent / "static" / "timeline.js").read_text(
        encoding="utf-8")
    fx = js[js.index("const fx = [];"):js.index('"No camera FX / color grade on this clip"')]
    assert "willReframe" in fx, (
        "the tooltip's FX list omits the reframe, so it can still print "
        '"No camera FX on this clip" while the render replaces the picture')


def test_one_helper_decides_everywhere():
    """The badge, the tooltip and the pre-render summary must agree.

    Three copies of 'is this clip reframed?' is the same bug again in
    three places, so there is one helper and they all call it.
    """
    from pathlib import Path
    js = (Path(__file__).resolve().parent.parent / "static" / "timeline.js").read_text(
        encoding="utf-8")
    assert js.count("function willReframe(") == 1, "more than one definition"
    # One definition plus three users. Counted without the paren because the
    # summary passes it by reference -- `n(willReframe)` -- not by calling it.
    assert js.count("willReframe") >= 4, (
        "badge, tooltip and pre-render summary should all go through it")


def test_the_helper_distinguishes_unset_from_false():
    """Mirrors the server: `!= null`, not truthiness."""
    from pathlib import Path
    js = (Path(__file__).resolve().parent.parent / "static" / "timeline.js").read_text(
        encoding="utf-8")
    body = js[js.index("function willReframe("):]
    body = body[:body.index("\n  }")]
    assert "!= null" in body, (
        "willReframe collapses an unset reframe into false, so a clip that "
        "never answered would stop showing the pack's split")


def test_the_summary_is_generated_from_the_clips():
    """Hand-written, it would go stale the first time an effect is added."""
    from pathlib import Path
    js = (Path(__file__).resolve().parent.parent / "static" / "timeline.js").read_text(
        encoding="utf-8")
    body = js[js.index("function renderWillDo("):]
    body = body[:body.index("\n  }")]
    for probe in ("willReframe", "punch_zoom", "ken_burns", "burn_captions", "cuts"):
        assert probe in body, f"the pre-render summary never mentions {probe}"
