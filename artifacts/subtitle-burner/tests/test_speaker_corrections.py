"""Correcting who said what, and having it show.

Two faults met here, both reported as one thing -- "the menu opens, but
it doesn't stick".

The correction itself was never broken. `/speakers/reassign` rewrites the
words and saves a fix file, `_stamp_job_speakers` replays it over a fresh
diarization, and the transcript pill updates. Driving the real page in a
browser showed the pill going Host -> Guest and staying.

What did not move was every OTHER view of who is speaking. The speaker
card re-ran `assign_speakers_to_words` from the analyser's answer, and
`_speaker_breakdown` counted seconds off the diarization segments --
which is precisely the thing being overridden. So reassigning half a
clip to a second person left the card reporting one speaker, the roles
computed from uncorrected words, and the colours unchanged. From the
user's seat, the correction had not stuck.

The second fault is why corrections were needed so often:
`assign_speakers_to_words` required strict containment, so a word in a
gap between two segments got no speaker at all -- the "words not being
accounted for" in the transcript.
"""
import json
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent


def _words(n, speaker="SPEAKER_00", step=0.5, dur=0.4):
    return [{"word": f"w{i}", "start": round(i * step, 3),
             "end": round(i * step + dur, 3), "speaker": speaker}
            for i in range(n)]


@pytest.fixture
def analysed(app_mod, monkeypatch, tmp_path):
    """A job the analyser heard as ONE speaker for the whole six seconds."""
    monkeypatch.setattr(app_mod, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "DB_PATH", tmp_path / "jobs.db")
    app_mod._db_init()
    jid = "spkfix"
    diar = [{"start": 0.0, "end": 6.0, "speaker": "SPEAKER_00"}]
    app_mod.jobs[jid] = {
        "status": "done", "filename": f"{jid}.mp4", "words": _words(12),
        "progress": 100, "output": None, "error": None, "reframe_ready": True,
    }
    (tmp_path / f"{jid}_reframe.json").write_text(
        json.dumps({"diarization": diar, "stats": {"speaker_count": 1},
                    "faces": []}), encoding="utf-8")
    yield jid, diar
    app_mod.jobs.pop(jid, None)


def _card(app_mod, jid):
    stats = app_mod.app.test_client().get(
        f"/reframe-status/{jid}").get_json()["stats"]
    return {
        "count": stats.get("speaker_count"),
        "ids": stats.get("speakers"),
        "roles": stats.get("speaker_roles") or {},
        "secs": {b["id"]: b["speech_sec"]
                 for b in stats.get("speaker_breakdown") or []},
    }


def _correct(app_mod, jid, starts, to):
    r = app_mod.app.test_client().post(
        f"/speakers/reassign/{jid}",
        json={"words": ["%.3f" % s for s in starts], "to": to})
    assert r.status_code == 200, r.get_json()
    return r.get_json()


# ---- the headline: a correction has to show on the card ---------------------

def test_a_correction_changes_the_speaker_count_the_card_reports(app_mod, analysed):
    """The bug, stated as the user hit it.

    They can hear two people. The analyser heard one. They reassign the
    second half by hand -- and the card still said "1 speaker", because
    it rebuilt the analyser's answer instead of reading theirs.
    """
    jid, _ = analysed
    before = _card(app_mod, jid)
    assert before["count"] == 1, "this fixture should start as one speaker"

    _correct(app_mod, jid, [i * 0.5 for i in range(6, 12)], "SPEAKER_01")

    after = _card(app_mod, jid)
    assert after["count"] == 2, (
        "the words now name two speakers and the card still reports "
        f"{after['count']} -- the correction did not reach it")
    assert after["ids"] == ["SPEAKER_00", "SPEAKER_01"]


def test_a_correction_moves_the_seconds_to_the_corrected_speaker(app_mod, analysed):
    jid, _ = analysed
    assert _card(app_mod, jid)["secs"] == {"SPEAKER_00": 6.0}
    _correct(app_mod, jid, [i * 0.5 for i in range(6, 12)], "SPEAKER_01")
    secs = _card(app_mod, jid)["secs"]
    assert secs == {"SPEAKER_00": 3.0, "SPEAKER_01": 3.0}, (
        f"half the words were reassigned, so the six seconds should split; "
        f"got {secs}")


def test_a_speaker_that_exists_only_because_of_a_correction_appears(app_mod, analysed):
    """"Someone else (new speaker)" invents a label with no segment of its
    own. Counting segments can never see it."""
    jid, _ = analysed
    r = _correct(app_mod, jid, [0.0, 0.5], "SPEAKER_07")
    assert r["speaker_count"] == 2
    card = _card(app_mod, jid)
    assert "SPEAKER_07" in (card["ids"] or []), (
        "a hand-made speaker has no diarization segment, so it shows only "
        "if the card reads the words")
    assert card["secs"].get("SPEAKER_07", 0) > 0


def test_the_roles_are_inferred_from_the_corrected_words(app_mod, analysed):
    """Interviewer / Guest comes off the words. Inferred from the
    analyser's version it is a guess about a conversation that is not the
    one in the file."""
    jid, diar = analysed
    words = app_mod.jobs[jid]["words"]
    for i, w in enumerate(words):
        w["word"] = "what happened next ?".split()[i % 4]
    _correct(app_mod, jid, [i * 0.5 for i in range(6, 12)], "SPEAKER_01")
    spoken = app_mod._spoken_with_fixes(jid, diar)
    assert {w["speaker"] for w in spoken} == {"SPEAKER_00", "SPEAKER_01"}, (
        "the view the roles are computed from still holds one speaker")


def test_every_read_only_view_goes_through_one_helper(app_mod):
    """Three copies of "who is speaking?" is this bug three times over."""
    src = (BURNER / "app.py").read_text(encoding="utf-8")
    fn = src[src.index("def reframe_status("):]
    fn = fn[:fn.index("\n@app.route")]
    assert "_spoken_with_fixes(" in fn, (
        "the speaker card derives speakers some other way than through the "
        "corrections helper, so a hand correction can be dropped again")
    assert "assign_speakers_to_words(" not in fn, (
        "the card calls the analyser's stamping directly, which rebuilds "
        "the answer the user overrode")


def test_reading_the_card_does_not_restamp_the_job(app_mod, analysed):
    """It is a view, and it must not write back.

    Tested with NO diarization on purpose. Given segments,
    assign_speakers_to_words already returns fresh dicts and the helper's
    own copy is invisible; given none it hands the job's real word dicts
    straight back, and that is the one path where applying the fixes
    would reach into the job. A first version of this test passed with
    the copy removed.
    """
    jid, _ = analysed
    # Stored as a correction but never applied to the job, which is what
    # a fix file left from an earlier run looks like. Going through
    # /speakers/reassign would not do: that route is meant to write the
    # job, so the word would already carry the new label and this test
    # could not tell a copy from a mutation.
    app_mod._save_speaker_fixes(jid, {"1.000": "SPEAKER_02"})
    spoken = app_mod._spoken_with_fixes(jid, [])
    assert spoken[2]["speaker"] == "SPEAKER_02", "the view lost the correction"
    assert app_mod.jobs[jid]["words"][2]["speaker"] == "SPEAKER_00", (
        "the helper wrote the correction into the job's own words while "
        "merely reading them")


def test_the_card_says_how_many_words_you_set_yourself(app_mod, analysed):
    """Honoured in silence, a correction looks the same as a discarded
    one -- which is how this read as not sticking. So the card counts
    them."""
    jid, _ = analysed
    stats = app_mod.app.test_client().get(
        f"/reframe-status/{jid}").get_json()["stats"]
    assert stats.get("speaker_corrections") == 0
    _correct(app_mod, jid, [0.0, 0.5, 1.0], "SPEAKER_01")
    stats = app_mod.app.test_client().get(
        f"/reframe-status/{jid}").get_json()["stats"]
    assert stats.get("speaker_corrections") == 3, (
        "the card cannot tell you your three corrections are in force")


def test_the_card_says_how_many_words_are_still_unassigned(app_mod, monkeypatch,
                                                           tmp_path):
    """The other half of "words not being accounted for": a gap between
    two DIFFERENT speakers is left alone by design, so the count has to
    be visible or those words are simply missing with no explanation."""
    monkeypatch.setattr(app_mod, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "DB_PATH", tmp_path / "jobs.db")
    app_mod._db_init()
    jid = "gapjob"
    diar = [{"start": 0.0, "end": 2.0, "speaker": "SPEAKER_00"},
            {"start": 3.0, "end": 5.0, "speaker": "SPEAKER_01"}]
    app_mod.jobs[jid] = {
        "status": "done", "filename": f"{jid}.mp4", "reframe_ready": True,
        "progress": 100, "output": None, "error": None,
        "words": [{"word": "w", "start": t, "end": t + 0.2}
                  for t in (1.0, 2.4, 2.6, 4.0)],
    }
    (tmp_path / f"{jid}_reframe.json").write_text(
        json.dumps({"diarization": diar, "stats": {}, "faces": []}),
        encoding="utf-8")
    try:
        stats = app_mod.app.test_client().get(
            f"/reframe-status/{jid}").get_json()["stats"]
        assert stats.get("unlabelled_words") == 2, (
            "two words sit in the turn boundary and the card does not say so")
    finally:
        app_mod.jobs.pop(jid, None)


def test_the_status_line_shows_both_counts():
    """The numbers exist on the wire; this is the bit the user reads."""
    js = (BURNER / "static" / "timeline.js").read_text(encoding="utf-8")
    fn = js[js.index("function refreshTlAnalyzeStatus("):]
    fn = fn[:fn.index("\n  function ")]
    for probe in ("speaker_corrections", "unlabelled_words"):
        assert probe in fn, (
            f"the speaker status line never mentions {probe}, so a "
            "correction is still honoured invisibly")


# ---- and it must not change what an uncorrected project reports -------------

def test_the_seconds_are_unchanged_when_nothing_was_corrected(app_mod):
    """The safety property the whole design rests on.

    With no correction, every word inside a segment carries that
    segment's own speaker, so splitting a segment's seconds between the
    speakers of its words must come out exactly where counting the
    segment did. Otherwise this change silently rewrites the numbers on
    every existing project.
    """
    diar = [{"start": 0.0, "end": 4.0, "speaker": "SPEAKER_00"},
            {"start": 4.0, "end": 10.0, "speaker": "SPEAKER_01"},
            {"start": 11.0, "end": 12.5, "speaker": "SPEAKER_00"}]
    words = app_mod.assign_speakers_to_words(
        [{"word": "w", "start": t, "end": t + 0.3}
         for t in [0.5, 1.5, 3.0, 4.5, 6.0, 8.0, 9.5, 11.2, 12.0]], diar)
    segments_only = app_mod._speaker_breakdown(diar)
    with_words = app_mod._speaker_breakdown(diar, words=words)
    assert with_words == segments_only, (
        "passing the words changed an uncorrected project's numbers:\n"
        f"  segments only: {segments_only}\n  with words:    {with_words}")


def test_a_split_segment_is_shared_out_by_how_many_words_each_side_holds(app_mod):
    """Proportion, not a straight halving.

    Ten words in one ten-second segment; two are corrected to a second
    speaker. That is 8s / 2s, and splitting the segment evenly between
    the two labels would report 5s each -- a wrong number that looks
    perfectly plausible. An earlier version of these tests only ever
    corrected exactly half the words, where even and proportional agree,
    so nothing caught it.
    """
    diar = [{"start": 0.0, "end": 10.0, "speaker": "SPEAKER_00"}]
    words = [{"word": "w", "start": i, "end": i + 0.5,
              "speaker": "SPEAKER_01" if i >= 8 else "SPEAKER_00"}
             for i in range(10)]
    secs = {b["id"]: b["speech_sec"]
            for b in app_mod._speaker_breakdown(diar, words=words)}
    assert secs == {"SPEAKER_00": 8.0, "SPEAKER_01": 2.0}, (
        f"eight words against two should be 8s/2s, not an even split; got {secs}")


def test_a_segment_holding_no_words_keeps_its_own_label(app_mod):
    """Silence, music, a cough. There are no words to apportion it by, so
    it stays with whoever the analyser gave it to."""
    diar = [{"start": 0.0, "end": 2.0, "speaker": "SPEAKER_00"},
            {"start": 5.0, "end": 9.0, "speaker": "SPEAKER_01"}]
    words = [{"word": "w", "start": 0.5, "end": 0.8, "speaker": "SPEAKER_00"}]
    secs = {b["id"]: b["speech_sec"]
            for b in app_mod._speaker_breakdown(diar, words=words)}
    assert secs == {"SPEAKER_00": 2.0, "SPEAKER_01": 4.0}, secs


# ---- words in the gaps ------------------------------------------------------

def _spk(app_mod, diar, *starts):
    got = app_mod.assign_speakers_to_words(
        [{"word": "x", "start": s, "end": s + 0.2} for s in starts], diar)
    return [w.get("speaker") for w in got]


SAME = [{"start": 0.0, "end": 2.0, "speaker": "SPEAKER_00"},
        {"start": 3.0, "end": 5.0, "speaker": "SPEAKER_00"}]
TURN = [{"start": 0.0, "end": 2.0, "speaker": "SPEAKER_00"},
        {"start": 3.0, "end": 5.0, "speaker": "SPEAKER_01"}]


def test_a_gap_inside_one_persons_turn_is_filled(app_mod):
    """2.0-3.0 is a breath in the middle of one person talking. A word
    there used to come out with no speaker: no colour, no lane, and
    invisible to the role inference."""
    assert _spk(app_mod, SAME, 1.0, 2.3, 4.0) == ["SPEAKER_00"] * 3


def test_a_gap_between_two_speakers_is_left_alone(app_mod):
    """The same shaped gap, and here filling it would put words in the
    wrong person's mouth. Unlabelled is the honest answer -- the user can
    assign it from the pill."""
    assert _spk(app_mod, TURN, 1.0, 2.3, 4.0) == [
        "SPEAKER_00", None, "SPEAKER_01"]


def test_words_outside_every_segment_stay_unlabelled(app_mod):
    """Before the first segment and after the last there is only one side,
    so the sides cannot agree."""
    assert _spk(app_mod, SAME, -5.0, 9.0) == [None, None]


def test_the_nearest_segment_on_each_side_is_the_one_consulted(app_mod):
    """The neighbour that counts is the adjacent one, not the last.

    The gap at 4.5 is flanked by SPEAKER_01 before and SPEAKER_01 after
    -- so it fills. The gap at 1.5 is flanked by SPEAKER_00 before and
    SPEAKER_01 after, and must not, even though a LATER segment is
    SPEAKER_00 again. Two segments sit on the far side of each gap on
    purpose: with only one, "nearest" and "outermost" are the same
    segment and a scan that kept overwriting its answer still passed.
    """
    diar = [{"start": 0.0, "end": 1.0, "speaker": "SPEAKER_00"},
            {"start": 2.0, "end": 3.0, "speaker": "SPEAKER_01"},
            {"start": 6.0, "end": 7.0, "speaker": "SPEAKER_01"},
            {"start": 8.0, "end": 9.0, "speaker": "SPEAKER_00"}]
    assert _spk(app_mod, diar, 4.5) == ["SPEAKER_01"], (
        "4.5 sits between two stretches of SPEAKER_01 and should fill")
    assert _spk(app_mod, diar, 1.5) == [None], (
        "1.5 is a turn boundary (SPEAKER_00 -> SPEAKER_01); a later "
        "SPEAKER_00 segment must not make the sides look like they agree")


# ---- the correction still outlives a fresh analysis ------------------------

def test_a_correction_outlives_a_re_analysis(app_mod, analysed):
    """Pinned because it is the part the user asked for in so many words:
    "if i re analyze again it should just do as it do ... but i override
    what it sets"."""
    jid, diar = analysed
    _correct(app_mod, jid, [1.0, 1.5], "SPEAKER_01")
    app_mod._stamp_job_speakers(jid, diar)  # the analyser insists on one voice
    got = {w["start"]: w["speaker"] for w in app_mod.jobs[jid]["words"]}
    assert got[1.0] == "SPEAKER_01" and got[1.5] == "SPEAKER_01", (
        "a fresh diarization overwrote the hand correction")
    assert got[2.0] == "SPEAKER_00", "it overwrote words it was not asked about"
