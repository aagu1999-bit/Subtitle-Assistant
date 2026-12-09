"""Who said it, checked against the words.

The report: a thirty-second clip of two people in a park -- already edited,
so music and sound effects run under the voices and a crowd cutaway closes
it -- came back from "Auto" as FOUR speakers, and the transcript showed the
speaker changing for a word or two in the middle of sentences.

Three things let that through:

* A person had to hold 4% of the talking. In thirty seconds that is about
  six tenths of a second, so anything passed.
* Nothing checked the analyser against the transcript. A voice that only
  ever appears for half a second inside somebody else's sentence, or that
  never says a word (the music), was a person like any other.
* The two sensitive passes agreeing with each other outranked the normal
  pass, though over music both split one person the same way.

pyannote cannot run here, so the passes are scripted, as in
test_speaker_count.py. What the analyser does to real audio needs real
audio; what the app concludes from it does not.
"""
import json
import sys

import pytest

import speaker_tidy as tidy

A, B, MUSIC, SFX = "SPEAKER_02", "SPEAKER_00", "SPEAKER_03", "SPEAKER_01"


def _say(t, text, step=0.3, dur=0.28):
    return [{"word": tok, "start": round(t + i * step, 3),
             "end": round(t + i * step + dur, 3)}
            for i, tok in enumerate(text.split())]


def _park_words():
    """What is actually said: three questions and their answers."""
    return (
        _say(0.6, "What do you do for a living?")
        + _say(3.0, "I run a dog walking business here in the city.")
        + _say(6.1, "We started with just two dogs last summer.")
        + _say(9.0, "How much does that make you every single month?")
        + _say(12.0, "Honestly it is around eight thousand dollars on a good month.")
        + _say(15.4, "Most of that comes from our regular weekly clients.")
        + _say(18.2, "And the rest is weekend boarding for people who travel.")
        + _say(21.6, "Would you recommend it to somebody starting out?")
        + _say(24.3, "Absolutely, just be ready to walk a lot.")
    )


def _park_heard():
    """What the analyser made of it: the two people, the music at each end
    as a voice of its own, three whooshes inside the answers as another,
    and one slip where the asker is heard inside the answer."""
    seg = lambda a, b, who: {"start": a, "end": b, "speaker": who}  # noqa: E731
    return [
        seg(0.0, 0.6, MUSIC),
        seg(0.6, 2.7, A),
        seg(3.0, 4.5, B), seg(4.5, 5.2, SFX), seg(5.2, 8.5, B),
        seg(9.0, 11.7, A),
        seg(12.0, 13.2, B), seg(13.2, 13.8, A), seg(13.8, 16.6, B),
        seg(16.6, 17.3, SFX), seg(17.3, 21.2, B),
        seg(21.6, 24.0, A),
        seg(24.3, 25.2, B), seg(25.2, 25.9, SFX), seg(25.9, 26.7, B),
        seg(27.0, 30.0, MUSIC),
    ]


def _install(app_mod, monkeypatch, by_level):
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
    segs = app_mod.diarize_audio(app_mod.UPLOAD_DIR / "tidy_probe.mp4",
                                 report=report, **kw)
    return calls, segs, report


def _same(heard):
    return {"normal": heard, "split": heard, "split_more": heard}


# ---- the reported case ----------------------------------------------------

def test_the_park_clip_was_four_speakers(app_mod, monkeypatch):
    """Without the transcript the four labels all clear the floors, at every
    sensitivity -- so the wrong answer even 'held steady'. This is the bug,
    kept as the baseline the next test is measured against."""
    calls, segs, rep = _run(app_mod, monkeypatch, _same(_park_heard()))
    assert rep["chosen"]["speaker_count"] == 4
    assert rep["confidence"] == "stable"


def test_the_park_clip_is_two_people_once_the_words_are_asked(app_mod,
                                                              monkeypatch):
    calls, segs, rep = _run(app_mod, monkeypatch, _same(_park_heard()),
                            words=_park_words())
    assert rep["chosen"]["speaker_count"] == 2, rep["chosen"]
    assert rep["confidence"] == "stable"
    assert rep["checked_against_words"] is True
    assert {s["speaker"] for s in segs} == {"SPEAKER_00", "SPEAKER_01"}
    # The asker speaks first, so the asker is the first speaker.
    assert segs[0]["speaker"] == "SPEAKER_00"
    # Both stray voices are reported as joined, not silently dropped.
    assert len(rep["folded"]) == 2
    assert {f["why"] for f in rep["folded"]} == {"words"}
    assert rep["passes"][0]["labels_found"] == 4


def test_nobody_changes_in_the_middle_of_a_sentence_afterwards(app_mod,
                                                               monkeypatch):
    """The other half of the report: the transcript flipping speaker for a
    word or two. Every sentence ends up with one speaker."""
    calls, segs, rep = _run(app_mod, monkeypatch, _same(_park_heard()),
                            words=_park_words())
    words = tidy.settle(app_mod.assign_speakers_to_words(_park_words(), segs))
    assert all(w.get("speaker") for w in words)
    for ph in tidy.phrases(words):
        assert len({words[i]["speaker"] for i in ph}) == 1, \
            " ".join(words[i]["word"] for i in ph)
    # And the questions belong to one person, the answers to the other.
    by_first = {words[ph[0]]["word"]: words[ph[0]]["speaker"]
                for ph in tidy.phrases(words)}
    assert by_first["What"] == by_first["How"] == by_first["Would"]
    assert by_first["I"] == by_first["Honestly"] == by_first["Absolutely,"]
    assert by_first["What"] != by_first["I"]


def test_the_slip_inside_the_answer_is_handed_back(app_mod, monkeypatch):
    """Six tenths of a second of the asker inside the guest's sentence was
    a cut to the asker's face mid-word. The segments follow the words."""
    calls, segs, rep = _run(app_mod, monkeypatch, _same(_park_heard()),
                            words=_park_words())
    at_13_5 = [s["speaker"] for s in segs if s["start"] <= 13.5 <= s["end"]]
    at_12_5 = [s["speaker"] for s in segs if s["start"] <= 12.5 <= s["end"]]
    assert at_13_5 == at_12_5 and len(at_13_5) == 1
    # Nobody is left talking over themselves (that draws a split screen).
    for o in app_mod.find_overlap_regions(segs):
        assert len(set(o["speakers"])) >= 2, o


# ---- the floor in a short clip ----------------------------------------------

def test_four_percent_of_a_short_clip_is_not_a_person(app_mod):
    """Fifteen seconds of talking: 4% is 0.6s. A 0.8s cough passed."""
    segs = [{"start": 0.0, "end": 7.0, "speaker": "SPEAKER_00"},
            {"start": 7.0, "end": 7.8, "speaker": "SPEAKER_05"},
            {"start": 8.0, "end": 15.0, "speaker": "SPEAKER_01"}]
    assert sorted(app_mod._substantial_speakers(segs)) == \
        ["SPEAKER_00", "SPEAKER_01"]


def test_a_quick_question_is_still_a_person(app_mod):
    """Street interviews are one short question and a long answer. The
    asker must not be folded into the guest."""
    segs = [{"start": 0.0, "end": 1.6, "speaker": "SPEAKER_00"},
            {"start": 2.0, "end": 28.0, "speaker": "SPEAKER_01"}]
    assert sorted(app_mod._substantial_speakers(segs)) == \
        ["SPEAKER_00", "SPEAKER_01"]
    words = _say(0.1, "What do you do?") + \
        _say(2.2, "I walk dogs all over the city for people who are at work.")
    out, folded = app_mod._speakers_the_words_keep(segs, words)
    assert {s["speaker"] for s in out} == {"SPEAKER_00", "SPEAKER_01"}
    assert folded == []


# ---- the picture as a second witness ----------------------------------------

def _counts(*ns):
    return [{"speaker_count": n, "capped": False} for n in ns]


def test_two_sensitive_passes_do_not_outvote_the_picture(app_mod):
    """Normal hears 2, both sensitive passes hear 4, and two people are on
    screen. Agreement between the two passes that split most readily is
    the weakest kind; the picture breaks the tie for the normal pass."""
    assert app_mod._choose_auto_result(_counts(2, 4, 4)) == (1, "stable")
    assert app_mod._choose_auto_result(_counts(2, 4, 4), seen=2) == (0, "picture")


def test_the_picture_allows_for_a_voice_off_camera(app_mod):
    """One more voice than faces is an interviewer behind the camera, and
    is exactly what the ladder exists to find."""
    assert app_mod._choose_auto_result(_counts(2, 3, 3), seen=2) == (1, "stable")
    assert app_mod._choose_auto_result(_counts(1, 2, 2), seen=1) == (1, "stable")


def test_the_picture_never_overrules_the_normal_pass(app_mod):
    """A panel of five with two of them in the sampled frames: the normal
    pass already says five, and nothing the picture shows changes that."""
    assert app_mod._choose_auto_result(_counts(5, 5), seen=2) == (0, "stable")
    assert app_mod._choose_auto_result(_counts(4, 5, 5), seen=2) == (1, "stable")
    # A crowd in a cutaway only ever makes the picture say MORE people,
    # which switches the rule off rather than inflating the count.
    assert app_mod._choose_auto_result(_counts(2, 4, 4), seen=6) == (1, "stable")


def test_the_picture_is_reported_when_it_decided(app_mod, monkeypatch):
    def n(k):
        return [{"start": i * 30.0, "end": (i + 1) * 30.0,
                 "speaker": f"SPEAKER_{i:02d}"} for i in range(k)]
    calls, segs, rep = _run(
        app_mod, monkeypatch,
        {"normal": n(2), "split": n(4), "split_more": n(4)}, seen_people=2)
    assert rep["chosen"]["speaker_count"] == 2
    assert rep["confidence"] == "picture"
    assert rep["seen_people"] == 2


def test_nobody_on_screen_is_no_evidence_about_the_count(app_mod, monkeypatch,
                                                         tmp_path):
    """A voice-over has no faces and any number of voices."""
    monkeypatch.setattr(app_mod, "UPLOAD_DIR", tmp_path)
    assert app_mod._people_seen("nothing-looked") is None
    app_mod._clip_brief_path("vo").write_text(json.dumps(
        {"version": app_mod.clip_brief.VERSION, "people": []}), encoding="utf-8")
    assert app_mod._people_seen("vo") is None
    app_mod._clip_brief_path("two").write_text(json.dumps(
        {"version": app_mod.clip_brief.VERSION,
         "people": [{"id": "P1"}, {"id": "P2"}]}), encoding="utf-8")
    assert app_mod._people_seen("two") == 2


# ---- what must survive --------------------------------------------------------

@pytest.mark.parametrize("kw", [{"num_speakers": 4}, {"sensitivity": "split"}])
def test_a_setting_you_chose_yourself_is_still_not_second_guessed(
        app_mod, monkeypatch, kw):
    calls, segs, rep = _run(app_mod, monkeypatch, _same(_park_heard()),
                            words=_park_words(), seen_people=2, **kw)
    assert len(calls) == 1
    assert rep["mode"] == "fixed"
    assert len({s["speaker"] for s in segs}) == 4


def test_too_little_transcript_is_not_a_witness(app_mod):
    """Three words cannot overrule the analyser about a whole clip."""
    heard = _park_heard()
    out, folded = app_mod._speakers_the_words_keep(heard, _say(0.6, "What do you"))
    assert out == heard and folded == []
    out, folded = app_mod._speakers_the_words_keep(heard, [])
    assert out == heard and folded == []


def test_someone_cutting_in_for_real_keeps_their_words():
    """No pause and no full stop, but eight words over two seconds is a
    person talking, not the analyser slipping."""
    words = _say(0.0, "so the thing I always tell people is that") + \
        _say(2.7, "wait hold on can I just say something here") + \
        _say(5.4, "you have to start small.")
    for i, w in enumerate(words):
        w["speaker"] = "B" if 9 <= i < 18 else "A"
    out = tidy.settle(words)
    assert [w["speaker"] for w in out] == [w["speaker"] for w in words]


def test_a_word_or_two_mid_sentence_goes_back_to_the_sentence():
    words = _say(0.0, "I run a dog walking business here in the city.")
    for i, w in enumerate(words):
        w["speaker"] = "X" if i in (4, 5) else "B"
    assert {w["speaker"] for w in tidy.settle(words)} == {"B"}
    # The input is not touched.
    assert words[4]["speaker"] == "X"


def test_a_turn_at_a_full_stop_or_a_pause_is_a_turn():
    q = _say(0.0, "What do you do?")
    a = _say(1.2, "Dogs.")                      # sentence end, no long pause
    b = _say(3.0, "walking them mostly")         # after a pause, no full stop
    for w in q:
        w["speaker"] = "A"
    for w in a + b:
        w["speaker"] = "B"
    out = tidy.settle(q + a + b)
    assert [w["speaker"] for w in out] == ["A"] * 4 + ["B"] * 4
    assert len(tidy.phrases(q + a + b)) == 3


def test_an_unlabelled_word_is_filled_only_where_nothing_can_go_wrong():
    words = _say(0.0, "I run a dog walking business")
    for i, w in enumerate(words):
        if i != 2:
            w["speaker"] = "B"
    assert all(w.get("speaker") == "B" for w in tidy.settle(words))
    # Between two people who each really hold the phrase, it stays unset.
    words = _say(0.0, "so the thing I always tell people is") + \
        _say(2.4, "um") + \
        _say(2.7, "wait hold on can I just say something")
    for i, w in enumerate(words):
        if i < 8:
            w["speaker"] = "A"
        elif i > 8:
            w["speaker"] = "B"
    assert tidy.settle(words)[8].get("speaker") is None


def test_one_stray_word_is_not_somebody():
    words = _say(0.0, "Wow.") + _say(1.0, "I run a dog walking business.")
    words[0]["speaker"] = "X"
    for w in words[1:]:
        w["speaker"] = "B"
    assert tidy.people(tidy.tidy(words)) == ["B"]
    # ...but a real, short reply is.
    words = _say(0.0, "Do you like it?") + _say(1.6, "Yeah, mostly.")
    for w in words[:4]:
        w["speaker"] = "A"
    for w in words[4:]:
        w["speaker"] = "B"
    assert sorted(tidy.people(tidy.tidy(words))) == ["A", "B"]


def test_two_voices_at_once_are_left_as_two_voices():
    """An overlap is drawn as a split screen. The words name one of the two
    talkers and cannot say the other was not also talking."""
    segs = [{"start": 0.0, "end": 6.0, "speaker": "A"},
            {"start": 2.0, "end": 3.0, "speaker": "B"}]
    words = _say(0.0, "I run a dog walking business here in the city.")
    for w in words:
        w["speaker"] = "A"
    out, moved = tidy.follow_words(segs, words)
    assert moved == 0 and out == segs


# ---- the transcript the page shows --------------------------------------------

@pytest.fixture
def park_job(app_mod, monkeypatch, tmp_path):
    monkeypatch.setattr(app_mod, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "DB_PATH", tmp_path / "jobs.db")
    app_mod._db_init()
    jid = "parkclip"
    app_mod.jobs[jid] = {
        "status": "done", "filename": f"{jid}.mp4", "words": _park_words(),
        "progress": 100, "output": None, "error": None, "reframe_ready": True,
    }
    yield jid
    app_mod.jobs.pop(jid, None)


def test_the_transcript_and_the_card_agree_on_two(app_mod, monkeypatch,
                                                  park_job):
    """End to end through the stored analysis: what Analyze writes, what
    the words are stamped with, and what the status line then counts."""
    calls, segs, rep = _run(app_mod, monkeypatch, _same(_park_heard()),
                            words=app_mod.jobs[park_job]["words"])
    (app_mod.UPLOAD_DIR / f"{park_job}_reframe.json").write_text(json.dumps(
        {"diarization": segs, "faces": [],
         "stats": {"speaker_count": len({s["speaker"] for s in segs}),
                   "speaker_detection": rep}}), encoding="utf-8")
    assert app_mod._stamp_job_speakers(park_job, segs) == len(_park_words())
    stats = app_mod.app.test_client().get(
        f"/reframe-status/{park_job}").get_json()["stats"]
    assert stats["speaker_count"] == 2
    assert stats["unlabelled_words"] == 0
    roles = stats["speaker_roles"]
    assert roles["SPEAKER_00"]["role"] == "Interviewer"
    assert roles["SPEAKER_01"]["role"] == "Guest"


def test_a_hand_correction_still_beats_the_tidy(app_mod, park_job):
    """Settling the phrases happens BEFORE your corrections are replayed,
    so a word you set mid-sentence stays where you put it."""
    heard = [s for s in _park_heard() if s["speaker"] in (A, B)]
    app_mod._stamp_job_speakers(park_job, heard)
    target = app_mod.jobs[park_job]["words"][10]          # inside an answer
    assert target["speaker"] == B
    r = app_mod.app.test_client().post(
        f"/speakers/reassign/{park_job}",
        json={"words": ["%.3f" % target["start"]], "to": A})
    assert r.status_code == 200, r.get_json()
    app_mod._stamp_job_speakers(park_job, heard)
    assert app_mod.jobs[park_job]["words"][10]["speaker"] == A
