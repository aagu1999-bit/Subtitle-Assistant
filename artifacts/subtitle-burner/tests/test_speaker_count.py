"""How many people are speaking -- the count "auto" reports.

The report: an interview between two people came back as six, with the
Speakers control on "Up to 6" and Sensitivity on Auto. Six is exactly the
ceiling, and that is the clue.

Auto listens at up to three sensitivities, each splitting voices more
readily than the last, and trusts a count two of them agree on. Two things
were wrong with that:

* A pass that reaches the ceiling did not count six people, it was STOPPED
  at six. The two sensitive passes both wanted more, both stopped there,
  and so "agreed" -- which was read as proof.
* The count was the number of LABELS. A laugh or a change of mic distance
  can earn a label, and the sensitive passes hand them out freely, so each
  one was counted as a person.

pyannote is not installed here, so these drive the ladder with scripted
passes. What a real voice does to each pass needs real audio; what the
ladder concludes from the passes does not.
"""
import sys

import pytest


def _install(app_mod, monkeypatch, by_level):
    """Script what each sensitivity returns: {level: [segments]}."""
    calls = []
    monkeypatch.setattr(app_mod, "_get_diarization_pipeline", lambda: object())
    monkeypatch.setattr(app_mod, "_diarization_torch_threads", lambda: 1)
    monkeypatch.setattr(app_mod, "_load_wav_waveform", lambda p: (None, 16000))
    monkeypatch.setattr(app_mod, "_safe_unlink", lambda p: None)
    monkeypatch.setitem(sys.modules, "torch", type(sys)("torch"))
    sys.modules["torch"].set_num_threads = lambda n: None
    monkeypatch.setattr(app_mod, "_extract_audio_for_diarization",
                        lambda src, dest: dest.write_bytes(b"RIFF" + b"\x00" * 64))

    def fake_pass(pipeline, waveform, sr, audio_path, call_kwargs, level):
        calls.append(level)
        return [dict(s) for s in by_level[level]]

    monkeypatch.setattr(app_mod, "_run_diarization_pass", fake_pass)
    return calls


def _run(app_mod, monkeypatch, by_level, **kw):
    calls = _install(app_mod, monkeypatch, by_level)
    report = {}
    segs = app_mod.diarize_audio(app_mod.UPLOAD_DIR / "count_probe.mp4",
                                 report=report, **kw)
    return calls, segs, report


def _even(n, each=30.0):
    """n speakers taking equal turns -- every one of them a real share."""
    return [{"start": i * each, "end": (i + 1) * each,
             "speaker": f"SPEAKER_{i:02d}"} for i in range(n)]


def _interview(fragments=0):
    """Two people trading 20s turns for ten minutes, plus *fragments* stray
    labels of about a second each dropped inside their turns."""
    segs = [{"start": t * 20.0, "end": t * 20.0 + 20.0,
             "speaker": "SPEAKER_00" if t % 2 == 0 else "SPEAKER_01"}
            for t in range(30)]
    for k in range(fragments):
        at = 45.0 + k * 97.0
        segs.append({"start": at, "end": at + 1.2,
                     "speaker": f"SPEAKER_{k + 2:02d}"})
    return sorted(segs, key=lambda s: s["start"])


# ---- the reported case ----------------------------------------------------

def test_two_passes_stopped_at_the_ceiling_are_not_an_agreement(app_mod,
                                                                 monkeypatch):
    """Normal hears 2. Both sensitive passes run into "Up to 6". That is two
    passes agreeing about the ceiling, not about the people."""
    calls, segs, rep = _run(
        app_mod, monkeypatch,
        {"normal": _even(2), "split": _even(6), "split_more": _even(6)},
        max_speakers=6, min_speakers=1)
    assert rep["chosen"]["speaker_count"] == 2, rep["chosen"]
    assert rep["confidence"] == "uncertain"
    assert {s["speaker"] for s in segs} == {"SPEAKER_00", "SPEAKER_01"}
    # And once a rung is capped the ones above it are not run: they split
    # more readily still, so they could only hit the same ceiling.
    assert calls == ["normal", "split"], calls
    assert rep["passes"][1]["capped"] is True


def test_a_count_that_is_only_the_ceiling_is_reported_as_the_ceiling(
        app_mod, monkeypatch):
    """When even the gentlest pass is stopped at the limit there is no
    count to give -- only "at least this many"."""
    calls, segs, rep = _run(
        app_mod, monkeypatch,
        {"normal": _even(4), "split": _even(4), "split_more": _even(4)},
        max_speakers=4, min_speakers=1)
    assert calls == ["normal"]
    assert rep["confidence"] == "capped"
    assert rep["ceiling"] == 4


def test_the_same_count_below_the_ceiling_still_holds(app_mod, monkeypatch):
    """The ceiling must not cost a real agreement underneath it."""
    calls, segs, rep = _run(
        app_mod, monkeypatch,
        {"normal": _even(3), "split": _even(3), "split_more": _even(5)},
        max_speakers=6, min_speakers=1)
    assert calls == ["normal", "split"]
    assert rep["confidence"] == "stable"
    assert rep["chosen"]["speaker_count"] == 3


def test_with_no_ceiling_a_runaway_count_is_not_trusted_either(app_mod,
                                                               monkeypatch):
    """"Auto" on the Speakers control sends no ceiling. A count that only
    grows with sensitivity is over-splitting; the answer is the normal
    pass, flagged."""
    calls, segs, rep = _run(
        app_mod, monkeypatch,
        {"normal": _even(2), "split": _even(9), "split_more": _even(14)})
    assert rep["chosen"]["speaker_count"] == 2
    assert rep["confidence"] == "uncertain"


# ---- a label is not a person ----------------------------------------------

def test_stray_labels_are_not_counted_as_people(app_mod, monkeypatch):
    """Two people and four one-second fragments is two people. Before, it
    was six -- at every sensitivity, so it even 'held steady'."""
    calls, segs, rep = _run(
        app_mod, monkeypatch,
        {"normal": _interview(4), "split": _interview(4),
         "split_more": _interview(4)})
    assert rep["chosen"]["speaker_count"] == 2, rep["chosen"]
    assert rep["confidence"] == "stable"
    assert {s["speaker"] for s in segs} == {"SPEAKER_00", "SPEAKER_01"}
    # What was folded is reported, so "2" can be read beside the evidence.
    assert len(rep["folded"]) == 4
    assert all(f["into"] in ("SPEAKER_00", "SPEAKER_01") for f in rep["folded"])
    assert rep["passes"][0]["labels_found"] == 6


def test_a_fragment_goes_to_whoever_was_speaking_around_it(app_mod):
    segs = [
        {"start": 0.0, "end": 20.0, "speaker": "SPEAKER_00"},
        {"start": 8.0, "end": 9.0, "speaker": "SPEAKER_07"},      # inside 00
        {"start": 20.0, "end": 40.0, "speaker": "SPEAKER_01"},
        {"start": 40.5, "end": 41.0, "speaker": "SPEAKER_08"},    # after 01
    ]
    out, folded = app_mod._fold_minor_speakers(
        segs, ["SPEAKER_00", "SPEAKER_01"])
    assert {s["speaker"] for s in out} == {"SPEAKER_00", "SPEAKER_01"}
    assert {f["id"]: f["into"] for f in folded} == \
        {"SPEAKER_07": "SPEAKER_00", "SPEAKER_08": "SPEAKER_01"}


def test_folding_never_makes_someone_overlap_themselves(app_mod):
    """find_overlap_regions reads two live segments as two people talking
    at once -- and the compositor draws that as a split screen. A fragment
    folded onto the stretch it sat inside must be joined to it."""
    out, _folded = app_mod._fold_minor_speakers(_interview(4),
                                                ["SPEAKER_00", "SPEAKER_01"])
    for o in app_mod.find_overlap_regions(out):
        assert len(set(o["speakers"])) >= 2, o
    # Nothing was lost off either end.
    assert min(s["start"] for s in out) == 0.0
    assert max(s["end"] for s in out) == 600.0


def test_a_third_person_with_a_real_share_is_still_a_person(app_mod,
                                                            monkeypatch):
    """The case the ladder was built for must survive: someone who holds a
    tenth of the talking is not a fragment."""
    three = _interview(0) + [{"start": 600.0, "end": 665.0,
                              "speaker": "SPEAKER_02"}]
    calls, segs, rep = _run(
        app_mod, monkeypatch,
        {"normal": _interview(0), "split": three, "split_more": three})
    assert rep["chosen"]["speaker_count"] == 3
    assert rep["confidence"] == "stable"
    assert "SPEAKER_02" in {s["speaker"] for s in segs}


def test_somebody_always_remains(app_mod):
    """Thirty voices of equal, tiny share: nobody clears the floor, and
    "no speakers" is still never the answer."""
    crowd = [{"start": float(i), "end": float(i) + 1.0,
              "speaker": f"SPEAKER_{i:02d}"} for i in range(30)]
    assert len(app_mod._substantial_speakers(crowd)) == 1
    assert app_mod._substantial_speakers([]) == []


# ---- what you asked for by name is left alone ------------------------------

@pytest.mark.parametrize("kw", [{"num_speakers": 6}, {"sensitivity": "split"}])
def test_a_setting_you_chose_yourself_is_not_second_guessed(app_mod,
                                                            monkeypatch, kw):
    """"Exactly 6" and a named single pass return what the model returned.
    Folding is part of working the count out, not of obeying one."""
    calls, segs, rep = _run(
        app_mod, monkeypatch,
        {"normal": _interview(4), "split": _interview(4),
         "split_more": _interview(4)}, **kw)
    assert len(calls) == 1
    assert rep["mode"] == "fixed"
    assert len({s["speaker"] for s in segs}) == 6


# ---- and they are numbered in the order they speak -------------------------

def test_the_first_voice_is_the_first_speaker(app_mod, monkeypatch):
    """The model numbers its clusters arbitrarily, and folding leaves holes.
    Two people must come back as the first and the second speaker, not as
    "Speaker 3" and "Speaker 5"."""
    odd = [dict(s, speaker={"SPEAKER_00": "SPEAKER_04",
                            "SPEAKER_01": "SPEAKER_02"}.get(s["speaker"],
                                                            s["speaker"]))
           for s in _interview(0)]
    calls, segs, rep = _run(app_mod, monkeypatch,
                            {"normal": odd, "split": odd, "split_more": odd})
    assert segs[0]["speaker"] == "SPEAKER_00"
    assert segs[1]["speaker"] == "SPEAKER_01"
    assert {s["speaker"] for s in segs} == {"SPEAKER_00", "SPEAKER_01"}
    assert [row["id"] for row in rep["passes"][0]["breakdown"]] == \
        ["SPEAKER_00", "SPEAKER_01"]
