"""Look first, then recommend: what kind of video this is, and what to make.

The rules are fixed, so they can be tested as rules: the same facts always
give the same answer, every recommendation says why, and every other
template is still on offer.
"""
import sys
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BURNER))

import path_suggest as ps  # noqa: E402


def _talk(seconds, *, questions=0, voices=None, every=0.4):
    """A transcript that talks for *seconds*, word after word."""
    words, t, i = [], 0.0, 0
    asked = 0
    gap = max(1, int(seconds / every) // (questions or 1))
    while t < seconds:
        text = "word"
        if questions and asked < questions and i and i % gap == 0:
            text, asked = "right?", asked + 1
        w = {"word": text, "start": round(t, 2), "end": round(t + every * 0.8, 2)}
        if voices:
            w["speaker"] = f"SPEAKER_{(int(t // 20)) % voices:02d}"
        words.append(w)
        t += every
        i += 1
    return words


def _brief(fmt, people=1, **kw):
    b = {"format": fmt, "summary": kw.pop("summary", ""),
         "people": [{"id": chr(65 + i), "role_guess": "guest"} for i in range(people)]}
    b.update(kw)
    return b


def _one(duration, words, brief=None):
    clip = ps.clip_facts(job_id="j", name="clip.mp4", duration=duration,
                         words=words, brief=brief)
    return ps.suggest([clip])


# ---- reading the transcript ------------------------------------------------

def test_the_transcript_is_measured_not_guessed():
    f = ps.transcript_facts(_talk(60, questions=4, voices=2), 120.0)
    assert 149 <= f["words"] <= 151
    assert f["questions"] == 4
    assert f["voices"] == 2
    # A minute of talking in a two-minute clip.
    assert 0.45 <= f["talk_share"] <= 0.55, f


def test_never_analysed_is_not_the_same_as_one_voice():
    assert ps.transcript_facts(_talk(30), 30.0)["voices"] is None
    assert ps.transcript_facts(_talk(30, voices=1), 30.0)["voices"] == 1


def test_a_stray_label_is_not_a_second_voice():
    words = _talk(60, voices=1)
    words[5]["speaker"] = "SPEAKER_09"          # one word in 150
    assert ps.transcript_facts(words, 60.0)["voices"] == 1


def test_a_long_silence_is_not_counted_as_talking():
    words = _talk(10) + [dict(w, start=w["start"] + 300, end=w["end"] + 300)
                         for w in _talk(10)]
    f = ps.transcript_facts(words, 320.0)
    assert f["talking_s"] < 25, f


# ---- what kind of video ----------------------------------------------------

def test_two_people_and_questions_is_an_interview():
    r = _one(840, _talk(800, questions=9, voices=2), _brief("interview", 2))
    d = r["detected"]
    assert d["kind"] == "interview" and d["label"] == "Interview"
    assert d["confidence"] == "high"          # seen AND heard
    assert "2 people on screen" in d["facts"]
    assert "2 voices heard" in d["facts"]
    assert "14 min" in d["facts"]
    assert "9 questions" in d["facts"]


def test_an_interviewer_off_camera_is_still_an_interview():
    """One face, but the model called it an interview and there are
    questions. Not knowing the voices lowers the confidence, not the call."""
    r = _one(300, _talk(280, questions=6), _brief("interview", 1))
    assert r["detected"]["kind"] == "interview"
    assert r["detected"]["confidence"] == "medium"
    assert any("Speakers have not been analysed" in m
               for m in r["detected"]["missing"])


def test_a_podcast_is_a_conversation_not_an_interview():
    r = _one(1800, _talk(1700, questions=12, voices=3), _brief("podcast", 3))
    assert r["detected"]["kind"] == "conversation"


def test_one_person_talking_is_to_camera():
    r = _one(75, _talk(70, questions=1, voices=1), _brief("talking_head", 1))
    assert r["detected"]["kind"] == "talking_head"
    assert r["detected"]["confidence"] == "high"


def test_a_screen_recording_is_seen_not_inferred():
    r = _one(400, _talk(380), _brief("screen_recording", 0,
                                     screen_content={"present": True}))
    assert r["detected"]["kind"] == "screen"


def test_footage_with_almost_no_words_is_footage():
    r = _one(90, _talk(4), _brief("event", 3))
    assert r["detected"]["kind"] == "footage"
    assert "little or no talking" in r["detected"]["facts"]


def test_without_the_picture_it_says_so_and_is_less_sure():
    r = _one(120, _talk(110, questions=2))
    d = r["detected"]
    assert d["kind"] == "talking_head"
    assert d["confidence"] == "low"
    assert any("picture could not be looked at" in m for m in d["missing"])
    assert d["based_on"] == ["the transcript"]


def test_a_bystander_is_not_who_the_video_is_of():
    brief = _brief("talking_head", 1)
    brief["people"].append({"id": "B", "role_guess": "bystander"})
    clip = ps.clip_facts(duration=60, words=_talk(55), brief=brief)
    assert clip["people"] == 1
    assert ps.detect(clip)["kind"] == "talking_head"


# ---- what to make of it ----------------------------------------------------

def test_a_long_interview_recommends_clips_and_still_offers_one_piece():
    r = _one(840, _talk(800, questions=9, voices=2), _brief("interview", 2))
    first, second = r["suggestions"][:2]
    assert first["template"] == "shorts" and first.get("recommended")
    assert "9 questions" in first["why"]
    assert 2 <= first["preset"]["count"] <= 8
    assert second["template"] == "tocamera" and not second.get("recommended")


def test_a_short_interview_recommends_one_piece():
    r = _one(100, _talk(95, questions=3, voices=2), _brief("interview", 2))
    assert r["suggestions"][0]["template"] == "tocamera"
    assert r["suggestions"][0]["preset"]["target_sec"] <= 90


def test_a_minute_to_camera_is_not_offered_as_clips():
    r = _one(60, _talk(55, voices=1), _brief("talking_head", 1))
    assert [s["template"] for s in r["suggestions"]] == ["tocamera"]


def test_footage_recommends_a_recap():
    r = _one(90, _talk(4), _brief("event", 3))
    assert r["suggestions"][0]["template"] == "recap"


def test_every_recommendation_says_why_and_exactly_one_is_recommended():
    for dur, words, brief in [
        (840, _talk(800, questions=9, voices=2), _brief("interview", 2)),
        (60, _talk(55), _brief("talking_head", 1)),
        (400, _talk(380), _brief("screen_recording", 0)),
        (90, _talk(4), None),
        (500, _talk(480), None),
    ]:
        r = _one(dur, words, brief)
        assert r["suggestions"], r
        assert all(s["why"] and s["title"] for s in r["suggestions"])
        assert sum(1 for s in r["suggestions"] if s.get("recommended")) == 1


def test_every_other_door_stays_open():
    r = _one(840, _talk(800, questions=9, voices=2), _brief("interview", 2))
    offered = {s["template"] for s in r["suggestions"]} | set(r["others"])
    assert offered == set(ps.TEMPLATES)
    assert not ({s["template"] for s in r["suggestions"]} & set(r["others"]))


def test_the_same_facts_always_give_the_same_answer():
    args = (840, _talk(800, questions=9, voices=2), _brief("interview", 2))
    assert _one(*args) == _one(*args)


# ---- several videos at once ------------------------------------------------

def _set(n, *, quiet=0, looked=True):
    """n clips: the first *quiet* are footage, the rest talk."""
    out = []
    for i in range(n):
        silent = i < quiet
        out.append(ps.clip_facts(
            job_id=str(i), name=f"clip{i}.mp4", duration=120,
            words=_talk(4) if silent else _talk(100, questions=2),
            brief=(_brief("event" if silent else "talking_head", 0 if silent else 1)
                   if looked else None)))
    return out


def test_different_people_is_interviews():
    r = ps.suggest(_set(3), {"people": "different", "place": "different", "note": "Three guests."})
    assert r["detected"]["kind"] == "several_interviews"
    assert r["suggestions"][0]["template"] == "interviews"
    assert r["suggestions"][0]["recommended"] is True
    assert r["detected"]["summary"] == "Three guests."
    assert "a frame from each compared side by side" in r["detected"]["based_on"]


def test_one_host_with_changing_guests_is_still_interviews():
    r = ps.suggest(_set(4), {"people": "host_same", "place": "same", "note": ""})
    assert r["suggestions"][0]["template"] == "interviews"
    assert "host" in r["detected"]["label"].lower()


def test_the_same_people_throughout_is_a_session():
    r = ps.suggest(_set(3), {"people": "same", "place": "same", "note": ""})
    assert r["detected"]["kind"] == "several_session"
    assert [s["template"] for s in r["suggestions"]][0] == "session"
    assert r["suggestions"][0]["preset"]["drop_retakes"] is True


def test_mostly_footage_is_a_recap_whoever_is_in_it():
    r = ps.suggest(_set(5, quiet=4), {"people": "same", "place": "same", "note": ""})
    assert r["detected"]["kind"] == "several_footage"
    assert r["suggestions"][0]["template"] == "recap"
    assert "1 with talking, 4 mostly footage" in r["detected"]["facts"]


def test_not_knowing_who_is_in_them_is_said_not_hidden():
    r = ps.suggest(_set(3, looked=False))
    d = r["detected"]
    assert d["kind"] == "several" and d["confidence"] == "low"
    assert any("same people or different people" in m for m in d["missing"])
    assert any("picture could not be looked at" in m for m in d["missing"])
    # A guess is still offered -- as the first option, not as nothing.
    assert r["suggestions"][0]["recommended"] is True


def test_every_clip_in_a_set_can_still_be_taken_on_its_own():
    r = ps.suggest(_set(3), {"people": "different", "place": "unclear", "note": ""})
    assert len(r["clips"]) == 3
    for c in r["clips"]:
        assert c["verdict"]["kind"] == "talking_head"
        assert c["suggestions"] and c["suggestions"][0]["recommended"] is True


def test_a_set_is_never_offered_a_template_that_takes_one_video():
    """Shorts for five videos would quietly use only the first."""
    r = ps.suggest(_set(5), None)
    offered = [s["template"] for s in r["suggestions"]] + r["others"]
    assert sorted(offered) == sorted(ps.MULTI_TEMPLATES)
    assert len(offered) == len(set(offered))


def test_an_answer_the_model_made_up_is_not_an_answer():
    assert ps.normalize_together({"people": "probably the same"}) is None
    assert ps.normalize_together("same") is None
    got = ps.normalize_together({"people": "SAME", "place": "a park", "note": " two  takes "})
    assert got == {"people": "same", "place": "unclear", "note": "two takes"}


def test_nothing_in_gives_nothing_out_rather_than_a_guess():
    r = ps.suggest([])
    assert r["detected"] is None and r["suggestions"] == []
    assert r["others"] == list(ps.TEMPLATES)


# --- the endpoints ---------------------------------------------------------
# The rules above are pure. These cover what the server adds around them:
# the brief is best-effort, the answer is kept, a choice survives a second
# look, and footage found to be recap material gets there without another
# upload.

@pytest.fixture
def served(app_mod, tmp_path, monkeypatch):
    """A transcribed job on a throwaway disk, with the brief under control."""
    jid = "c" * 32
    uploads, assets = tmp_path / "uploads", tmp_path / "assets"
    uploads.mkdir()
    video = uploads / f"{jid}.mp4"
    video.write_bytes(b"not really a video")
    state = {"jid": jid, "brief": None, "error": None, "looks": 0,
             "uploads": uploads, "assets": assets, "video": video}

    def make(job_id, force=False):
        state["looks"] += 1
        if state["error"]:
            raise RuntimeError(state["error"])
        return state["brief"]

    monkeypatch.setattr(app_mod, "UPLOAD_DIR", uploads)
    monkeypatch.setattr(app_mod, "ASSET_DIR", assets)
    monkeypatch.setattr(app_mod, "find_video_path",
                        lambda j: video if j == jid else None)
    monkeypatch.setattr(app_mod, "_ffprobe_duration", lambda p: 400.0)
    monkeypatch.setattr(app_mod, "_media_duration", lambda p: 400.0)
    monkeypatch.setattr(app_mod, "_ensure_asset_thumb", lambda a: None)
    monkeypatch.setattr(app_mod, "_job_clip_brief", lambda j: None)
    monkeypatch.setattr(app_mod, "_make_clip_brief", make)
    monkeypatch.setattr(app_mod, "_vision_llm_available", lambda: True)
    app_mod.jobs[jid] = {"status": "awaiting_edit", "filename": "chat.mp4",
                         "words": _talk(400, questions=9)}
    state["client"] = app_mod.app.test_client()
    yield state
    app_mod.jobs.pop(jid, None)


INTERVIEW_BRIEF = {
    "format": "interview", "duration": 400.0,
    "summary": "Two people at a table, one asking.",
    "people": [{"role_guess": "host"}, {"role_guess": "guest"}],
    "screen_content": {"present": False},
}


def test_no_videos_is_refused(served):
    assert served["client"].post("/suggest-path", json={}).status_code == 400


def test_a_video_that_is_gone_says_so(served):
    r = served["client"].post("/suggest-path", json={"job_ids": ["f" * 32]})
    assert r.status_code == 404 and "add it again" in r.get_json()["error"]


def test_the_answer_uses_the_picture_and_is_kept(app_mod, served):
    served["brief"] = INTERVIEW_BRIEF
    r = served["client"].post("/suggest-path", json={"job_ids": [served["jid"]]})
    body = r.get_json()
    assert r.status_code == 200
    assert body["detected"]["kind"] == "interview"
    assert "the picture" in body["detected"]["based_on"]
    assert body["suggestions"][0]["template"] == "shorts"
    assert body["suggestions"][0]["recommended"] is True
    assert body["picture"] == {"available": True, "errors": {}, "together": None}
    kept = app_mod._job_path_verdict(served["jid"])
    assert kept["verdict"]["kind"] == "interview" and kept["chosen"] is None


def test_without_the_picture_it_still_answers_and_says_why(served):
    served["error"] = "No vision model is configured"
    r = served["client"].post("/suggest-path", json={"job_ids": [served["jid"]]})
    body = r.get_json()
    assert r.status_code == 200, "a brief that failed cost the person their answer"
    assert body["detected"]["kind"] == "talking_head"
    assert body["detected"]["confidence"] == "low"
    assert any("picture" in m for m in body["detected"]["missing"])
    assert body["picture"]["errors"] == {served["jid"]: "No vision model is configured"}
    assert body["suggestions"], "no path was offered"


def test_a_choice_is_recorded_and_survives_a_second_look(app_mod, served):
    served["brief"] = INTERVIEW_BRIEF
    c, jid = served["client"], served["jid"]
    c.post("/suggest-path", json={"job_ids": [jid]})
    r = c.post("/suggest-path/choose",
               json={"job_ids": [jid], "template": "tocamera", "recommended": False})
    assert r.status_code == 200
    chosen = app_mod._job_path_verdict(jid)["chosen"]
    assert chosen["template"] == "tocamera" and chosen["recommended"] is False
    c.post("/suggest-path", json={"job_ids": [jid]})
    again = app_mod._job_path_verdict(jid)
    assert again["chosen"]["template"] == "tocamera", "looking again forgot the choice"
    assert again["verdict"]["kind"] == "interview"


def test_a_choice_must_be_a_real_template_and_a_real_video(served):
    c = served["client"]
    bad = c.post("/suggest-path/choose",
                 json={"job_ids": [served["jid"]], "template": "podcast"})
    assert bad.status_code == 400
    gone = c.post("/suggest-path/choose",
                  json={"job_ids": ["f" * 32], "template": "shorts"})
    assert gone.status_code == 404


def test_recap_gets_the_video_without_a_second_upload(app_mod, served):
    c, jid, batch = served["client"], served["jid"], "b" * 32
    r = c.post("/suggest-path/to-recap", json={"job_id": jid, "project_id": batch})
    body = r.get_json()
    assert r.status_code == 200 and body["kind"] == "video" and not body["reused"]
    stored = served["assets"] / f"{body['asset_id']}.mp4"
    assert stored.read_bytes() == served["video"].read_bytes()
    assert served["video"].exists(), "the job lost its video"
    meta = app_mod._read_asset_meta(body["asset_id"])
    assert meta["project_id"] == batch and meta["filename"] == "chat.mp4"
    # Asked again for the same recap, it is the same asset, not a copy.
    again = c.post("/suggest-path/to-recap", json={"job_id": jid, "project_id": batch})
    assert again.get_json() == {"asset_id": body["asset_id"], "kind": "video", "reused": True}
    assert len(list(served["assets"].glob("*.mp4"))) == 1


def test_recap_refuses_what_it_cannot_place(served):
    c = served["client"]
    assert c.post("/suggest-path/to-recap",
                  json={"job_id": "f" * 32, "project_id": "b" * 32}).status_code == 404
    assert c.post("/suggest-path/to-recap",
                  json={"job_id": served["jid"], "project_id": "nope"}).status_code == 400


# --- the page ---------------------------------------------------------------

APP_JS = (BURNER / "static" / "app.js").read_text(encoding="utf-8")
INDEX = (BURNER / "templates" / "index.html").read_text(encoding="utf-8")


def test_the_way_in_is_on_the_welcome_screen():
    assert 'data-tpl="auto"' in INDEX, "no look-first card on the welcome screen"
    assert "auto:" in INDEX.split("var TEMPLATE_ROUTES")[1].split("};")[0]
    assert "auto:" in APP_JS.split("const TEMPLATE_SETUPS")[1].split("tocamera:")[0]


def test_every_template_the_server_can_suggest_exists_on_the_page():
    for key in ps.TEMPLATES:
        assert f'key: "{key}"' in INDEX, f"{key} is suggested but has no card"
        assert f"{key}:" in INDEX.split("var TEMPLATE_ROUTES")[1].split("};")[0], \
            f"{key} is suggested but leads nowhere"


def test_one_dropped_video_is_looked_at_before_anything_is_built():
    handle = APP_JS.split("function handleFiles(files)")[1].split("\nfunction ")[0]
    ask = handle.index('openTemplateSetup("auto"')
    assert "_onWelcomeScreen()" in handle[:ask]
    assert ask < handle.index("_ingestBusy += 1"), \
        "the drop starts a plain upload before it asks what the video is"


def test_a_suggestion_fills_in_this_video_only():
    """The suggested numbers must not become the saved defaults."""
    body = APP_JS.split("function _tplRenderSetupBody()")[1].split("\nfunction ")[0]
    assert "Object.assign({}, _tplLoadCfg(_tplSetupKey), _tplSetupPreset || {})" in body
    close = APP_JS.split("function closeTemplateSetup()")[1].split("\nfunction ")[0]
    assert "_tplSetupPreset = null" in close


def test_a_failed_probe_does_not_make_a_talking_video_three_seconds_long(app_mod, served, monkeypatch):
    served["error"] = "no model"
    monkeypatch.setattr(app_mod, "_ffprobe_duration", lambda p: 0.0)
    body = served["client"].post("/suggest-path", json={"job_ids": [served["jid"]]}).get_json()
    assert body["clips"][0]["duration"] >= 399, body["clips"][0]["duration"]
    assert body["suggestions"][0]["template"] == "shorts", \
        "six minutes of talking was treated as a short clip"


# ---- several videos through the endpoint -----------------------------------

@pytest.fixture
def served_three(app_mod, served, monkeypatch):
    """Two more transcribed jobs beside the first, and a scripted comparison."""
    ids = [served["jid"], "d" * 32, "a" * 32]
    paths = {served["jid"]: served["video"]}
    for jid in ids[1:]:
        paths[jid] = served["uploads"] / f"{jid}.mp4"
        paths[jid].write_bytes(b"x")
        app_mod.jobs[jid] = {"status": "awaiting_edit", "filename": f"{jid[:3]}.mp4",
                             "words": _talk(100, questions=2)}
    served.update(ids=ids, compared=0, answer={"people": "different", "place": "same",
                                               "note": "Three people at the same event."})

    def frames(path, times, out_dir, stem, ffmpeg="ffmpeg", width=360):
        f = Path(out_dir) / f"{stem}_qa0.jpg"
        f.write_bytes(b"jpg")
        return [{"t": times[0], "file": f.name, "path": f}]

    def model(prompt, images):
        served["compared"] += 1
        served["labels"] = [t for t, _ in images]
        if served["answer"] is None:
            raise RuntimeError("model is down")
        return served["answer"]

    monkeypatch.setattr(app_mod, "CACHE_DIR", served["uploads"])
    monkeypatch.setattr(app_mod, "find_video_path", lambda j: paths.get(j))
    monkeypatch.setattr(app_mod.qa, "extract_keyframes", frames)
    monkeypatch.setattr(app_mod, "_gemini_vision_json", model)
    yield served
    for jid in ids[1:]:
        app_mod.jobs.pop(jid, None)


def test_several_are_compared_once_and_the_frames_are_not_left_behind(app_mod, served_three):
    s = served_three
    body = s["client"].post("/suggest-path", json={"job_ids": s["ids"]}).get_json()
    assert body["detected"]["kind"] == "several_interviews"
    assert body["detected"]["summary"] == "Three people at the same event."
    assert body["suggestions"][0]["template"] == "interviews"
    assert s["labels"] == [1.0, 2.0, 3.0], "the frames were not labelled by clip number"
    assert not list(s["uploads"].glob("*_qa*.jpg")), "the compared frames were left behind"
    # The same set again, in another order, is not sent to the model again.
    s["client"].post("/suggest-path", json={"job_ids": list(reversed(s["ids"]))})
    assert s["compared"] == 1
    kept = app_mod._job_path_verdict(s["ids"][1])
    assert kept["group"]["kind"] == "several_interviews"
    assert sorted(kept["group"]["with"]) == sorted(s["ids"])


def test_a_comparison_that_failed_still_gives_an_answer(served_three):
    s = served_three
    s["answer"] = None
    r = s["client"].post("/suggest-path", json={"job_ids": s["ids"]})
    body = r.get_json()
    assert r.status_code == 200
    assert body["detected"]["kind"] == "several" and body["detected"]["confidence"] == "low"
    assert body["picture"]["together"] == "model is down"
    assert body["suggestions"], "a failed comparison left nothing to pick"


def test_the_same_video_twice_is_one_video(served):
    body = served["client"].post(
        "/suggest-path", json={"job_ids": [served["jid"], served["jid"]]}).get_json()
    assert len(body["clips"]) == 1 and body["detected"]["kind"] != "several"


def test_the_interviews_list_keeps_its_ticks_when_it_redraws():
    """It redraws on every jobs poll; the videos handed over must stay ticked."""
    body = APP_JS.split("function renderMultiInterviewJobs()")[1].split("\nfunction ")[0]
    kept = body.index("const ticked = new Set(")
    assert kept < body.index('multiJobListEl.innerHTML = ""'), "the ticks are read after they are wiped"
    assert "cb.checked = ticked.has(j.job_id)" in body


def test_videos_already_in_the_app_can_be_ticked_several_at_a_time():
    auto = APP_JS.split("const TEMPLATE_SETUPS")[1].split("tocamera:")[0]
    assert "multi: true" in auto and "pickOpen: true" in auto
    rows = APP_JS.split("function _tplRenderExistingList()")[1].split("\nfunction ")[0]
    assert "_tplSetupFiles.splice(at, 1)" in rows, "a ticked video cannot be unticked"
    assert "TPL_MAX_VIDEOS" in rows, "nothing stops more videos than the server looks at"


def test_a_few_videos_on_the_welcome_screen_are_not_asked_about_recap_first():
    handle = APP_JS.split("function handleFiles(files)")[1].split("\nfunction ")[0]
    assert "!lookFirst && _looksLikeRecapDrop(all)" in handle
    assert 'openTemplateSetup("auto", { files: dropped, start: true })' in handle
