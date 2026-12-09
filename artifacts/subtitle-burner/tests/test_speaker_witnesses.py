"""The other witnesses "auto" consults: the picture and the sound.

The voice model was being asked the hardest question it has -- how many
people are there -- from sound alone, over music. Two cheap things were
already known and not used:

* The picture. A look at a few frames says how many people are talking.
  On a short clip that is now the limit the model listens within.
* The sound. People talking leave gaps; a finished edit with music under
  it never goes quiet. Over a bed the sensitive passes split one voice in
  two, so "auto" stays on the normal pass.

pyannote cannot run here, so the passes are scripted.
"""
import sys

import pytest

import clip_brief


def _install(app_mod, monkeypatch, by_level, waveform=None, sr=16000):
    calls = []
    monkeypatch.setattr(app_mod, "_get_diarization_pipeline", lambda: object())
    monkeypatch.setattr(app_mod, "_diarization_torch_threads", lambda: 1)
    monkeypatch.setattr(app_mod, "_load_wav_waveform", lambda p: (waveform, sr))
    monkeypatch.setattr(app_mod, "_safe_unlink", lambda p: None)
    monkeypatch.setitem(sys.modules, "torch", type(sys)("torch"))
    sys.modules["torch"].set_num_threads = lambda n: None
    monkeypatch.setattr(app_mod, "_extract_audio_for_diarization",
                        lambda src, dest: dest.write_bytes(b"RIFF" + b"\x00" * 64))

    def fake_pass(pipeline, wf, rate, audio_path, call_kwargs, level):
        calls.append((level, dict(call_kwargs)))
        return [dict(s) for s in by_level[level]]

    monkeypatch.setattr(app_mod, "_run_diarization_pass", fake_pass)
    return calls


def _run(app_mod, monkeypatch, by_level, waveform=None, **kw):
    calls = _install(app_mod, monkeypatch, by_level, waveform=waveform)
    report = {}
    segs = app_mod.diarize_audio(app_mod.UPLOAD_DIR / "witness_probe.mp4",
                                 report=report, **kw)
    return calls, segs, report


def _turns(n, each=5.0):
    return [{"start": i * each, "end": (i + 1) * each,
             "speaker": f"SPEAKER_{i:02d}"} for i in range(n)]


def _words(until):
    return [{"word": f"w{i}.", "start": i * 0.5, "end": i * 0.5 + 0.4}
            for i in range(int(until * 2))]


# ---- the sound ----------------------------------------------------------------

def _talk(np, seconds=30, sr=16000, bed=0.0, seed=7):
    """Bursts of sound with real gaps between them, like speech; `bed` adds
    something that plays under all of it."""
    rng = np.random.default_rng(seed)
    x = np.zeros(seconds * sr, dtype=np.float32)
    t = 0.0
    while t < seconds:
        say = rng.uniform(1.0, 2.5)
        a, b = int(t * sr), int(min(seconds, t + say) * sr)
        x[a:b] = rng.normal(0, 0.12, b - a)
        t += say + rng.uniform(0.3, 0.8)             # the pause
    x += rng.normal(0, 0.0008, len(x)).astype(np.float32)   # a quiet room
    if bed:
        x += (bed * np.sin(2 * np.pi * 220 * np.arange(len(x)) / sr)).astype(np.float32)
    return x


def test_talking_in_a_quiet_room_goes_quiet_between_sentences(app_mod):
    np = pytest.importorskip("numpy")
    got = app_mod._sound_bed(_talk(np), 16000)
    assert got["bed"] is False and got["quiet_share"] > 0.15, got


def test_music_under_the_voices_never_goes_quiet(app_mod):
    np = pytest.importorskip("numpy")
    got = app_mod._sound_bed(_talk(np, bed=0.04), 16000)
    assert got["bed"] is True and got["quiet_share"] < 0.05, got


def test_too_little_sound_is_not_judged(app_mod):
    np = pytest.importorskip("numpy")
    assert app_mod._sound_bed(None, 16000) is None
    assert app_mod._sound_bed(_talk(np, seconds=5), 16000) is None
    assert app_mod._sound_bed(np.zeros(16000 * 30, dtype=np.float32), 16000) is None


def test_over_a_bed_auto_does_not_climb(app_mod, monkeypatch):
    """Normal hears 2; the sensitive passes would have heard 4 and agreed
    with each other. They are not run."""
    np = pytest.importorskip("numpy")
    calls, segs, rep = _run(
        app_mod, monkeypatch,
        {"normal": _turns(2), "split": _turns(4), "split_more": _turns(4)},
        waveform=_talk(np, bed=0.04))
    assert [c[0] for c in calls] == ["normal"]
    assert rep["mode"] == "auto" and rep["sound_bed"] is True
    assert rep["chosen"]["speaker_count"] == 2
    # Still worked out, not obeyed: the speakers are numbered as they speak.
    assert segs[0]["speaker"] == "SPEAKER_00"


def test_in_clean_sound_the_ladder_still_climbs(app_mod, monkeypatch):
    """The quiet third voice the ladder exists for is still found."""
    np = pytest.importorskip("numpy")
    calls, segs, rep = _run(
        app_mod, monkeypatch,
        {"normal": _turns(2), "split": _turns(3), "split_more": _turns(3)},
        waveform=_talk(np))
    assert [c[0] for c in calls] == ["normal", "split", "split_more"]
    assert rep["sound_bed"] is False
    assert rep["chosen"]["speaker_count"] == 3


def test_a_pass_you_named_is_not_touched_by_the_sound(app_mod, monkeypatch):
    np = pytest.importorskip("numpy")
    calls, segs, rep = _run(
        app_mod, monkeypatch,
        {"normal": _turns(2), "split": _turns(4), "split_more": _turns(4)},
        waveform=_talk(np, bed=0.04), sensitivity="split", seen_people=2)
    assert calls == [("split", {})]
    assert rep["mode"] == "fixed" and rep["sound_bed"] is None
    assert len({s["speaker"] for s in segs}) == 4


# ---- the picture ----------------------------------------------------------------

def _brief(people, frames=()):
    return {"version": clip_brief.VERSION,
            "people": [{"id": i, "role_guess": r} for i, r in people],
            "frames": [{"t": t, "shot": shot, "people": list(ids)}
                       for t, shot, ids in frames]}


def test_a_crowd_in_a_cutaway_is_not_in_the_conversation():
    """The reported clip: two people talking, then a crowd shot."""
    b = _brief([("A", "host"), ("B", "guest"), ("C", "unknown"), ("D", "unknown")],
               [(0.0, "medium", "AB"), (12.0, "close", "B"),
                (28.0, "broll", "CD")])
    assert clip_brief.people_in_conversation(b) == 2


def test_a_passer_by_is_not_in_the_conversation():
    b = _brief([("A", "subject"), ("B", "bystander")], [(0.0, "wide", "AB")])
    assert clip_brief.people_in_conversation(b) == 1


def test_someone_named_but_never_placed_still_counts():
    """No frame lists them, which is no evidence they are a cutaway."""
    b = _brief([("A", "host"), ("B", "guest")], [(0.0, "medium", "A")])
    assert clip_brief.people_in_conversation(b) == 2


def test_an_empty_picture_says_nothing():
    assert clip_brief.people_in_conversation(None) is None
    assert clip_brief.people_in_conversation(_brief([])) is None
    assert clip_brief.people_in_conversation(
        _brief([("A", "bystander")], [(0.0, "broll", "A")])) is None


def test_a_short_clip_is_listened_to_within_the_picture(app_mod, monkeypatch):
    """Two people seen: the model is told at most three (one off camera),
    and joins the closest voices itself."""
    calls, segs, rep = _run(
        app_mod, monkeypatch,
        {"normal": _turns(2), "split": _turns(2), "split_more": _turns(2)},
        words=_words(10), seen_people=2)
    assert all(kw == {"max_speakers": 3} for _lvl, kw in calls)
    assert rep["picture_limit"] == 3 and rep["seen_people"] == 2
    assert rep["chosen"]["speaker_count"] == 2
    assert rep["confidence"] == "stable"


def test_reaching_the_pictures_limit_is_an_answer_not_a_cut_off(app_mod,
                                                                monkeypatch):
    """Three voices with two people seen is someone off camera. It is not
    reported as "your limit of 3" -- nobody set one."""
    calls, segs, rep = _run(
        app_mod, monkeypatch,
        {"normal": _turns(3), "split": _turns(3), "split_more": _turns(3)},
        words=_words(15), seen_people=2)
    assert rep["chosen"]["speaker_count"] == 3
    assert rep["confidence"] == "stable"
    assert rep["ceiling"] is None
    assert not any(p["capped"] for p in rep["passes"])


def test_a_limit_you_set_is_not_replaced_by_the_pictures(app_mod, monkeypatch):
    calls, segs, rep = _run(
        app_mod, monkeypatch,
        {"normal": _turns(2), "split": _turns(2), "split_more": _turns(2)},
        words=_words(10), seen_people=2, max_speakers=6)
    assert all(kw == {"max_speakers": 6} for _lvl, kw in calls)
    assert rep["picture_limit"] is None and rep["ceiling"] == 6


def test_a_long_video_is_not_limited_by_a_handful_of_frames(app_mod,
                                                            monkeypatch):
    """Eight frames cover thirty seconds. They do not cover an hour, and a
    panelist who is in none of them must not be merged away."""
    long = [{"start": i * 300.0, "end": (i + 1) * 300.0,
             "speaker": f"SPEAKER_{i:02d}"} for i in range(4)]
    calls, segs, rep = _run(
        app_mod, monkeypatch,
        {"normal": long, "split": long, "split_more": long},
        words=_words(1200), seen_people=2)
    assert all(kw == {} for _lvl, kw in calls)
    assert rep["picture_limit"] is None
    assert rep["chosen"]["speaker_count"] == 4
