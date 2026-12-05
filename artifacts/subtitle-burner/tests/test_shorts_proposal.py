"""Short clips proposed from what was found in the video.

Two promises. The model that picks clips is told what the first look
found -- who is in it, what kind of video it is, what the editor wants --
instead of a bare transcript. And when there is no model to ask, clips are
still offered: cut on the questions and pauses in the words, whole
sentences only, and labelled as what they are.
"""
import json
import sys
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BURNER))

import path_suggest as ps  # noqa: E402


def W(text, t0=0.0, step=0.4):
    """Words from a line. '@SPEAKER_01' switches the voice; '|' is a 2s pause."""
    out, t, spk = [], t0, ""
    for tok in text.split():
        if tok.startswith("@"):
            spk = tok[1:]
            continue
        if tok == "|":
            t += 2.0
            continue
        w = {"word": tok, "start": round(t, 2), "end": round(t + step * 0.8, 2)}
        if spk:
            w["speaker"] = spk
        out.append(w)
        t += step
    return out


ANSWER = ("I started with one club and it grew from there. Every club has a story. "
          "We post three times a week and the members love it. It changed everything for us. ")
INTERVIEW = W(
    "@SPEAKER_00 I'm here with Monique Kai so tell me how did it start? "
    "@SPEAKER_01 " + ANSWER * 2 +
    "@SPEAKER_00 And what would you tell someone starting today? "
    "@SPEAKER_01 " + ANSWER * 2 +
    "@SPEAKER_00 Where can people find you online? "
    "@SPEAKER_01 " + ANSWER)
TALK = W(("Pricing is the thing nobody teaches you. You guess and you hope. "
          "Then one day you raise it and nothing bad happens. | ") * 8)


# ---- from the words alone ---------------------------------------------------------

def test_in_an_interview_every_clip_is_an_answer():
    clips = ps.propose_shorts(INTERVIEW, count=3, clip_sec=30)
    assert len(clips) == 3
    asked = [w["start"] for w in INTERVIEW if w["word"].endswith("?")]
    for clip, q in zip(clips, asked):
        assert clip["start_time"] > q, "starts after its question"
        assert clip["title"].endswith("?"), "and is named by it"
    assert clips[0]["hook_quote"].startswith("I started with one club")


def test_a_clip_begins_and_ends_on_a_whole_sentence_and_fits_the_length():
    for words in (INTERVIEW, TALK):
        starts = {words[0]["start"]} | {b["start"] for a, b in zip(words, words[1:])
                                        if a["word"][-1] in ".?!"}
        ends = {w["end"] for w in words if w["word"][-1] in ".?!"}
        for clip in ps.propose_shorts(words, count=4, clip_sec=20):
            assert clip["start_time"] in starts and clip["end_time"] in ends
            assert clip["end_time"] - clip["start_time"] <= 22.0


def test_an_answer_never_runs_into_the_next_question():
    clips = ps.propose_shorts(INTERVIEW, count=3, clip_sec=120)
    asked = [w for w in INTERVIEW if w["word"].endswith("?")]
    assert clips[0]["end_time"] < asked[1]["start"]


def test_one_voice_is_clipped_across_the_whole_video_not_its_first_minute():
    clips = ps.propose_shorts(TALK, count=4, clip_sec=12)
    assert len(clips) == 4
    total = TALK[-1]["end"]
    assert clips[0]["start_time"] < total * 0.25 and clips[-1]["start_time"] > total * 0.6
    for a, b in zip(clips, clips[1:]):
        assert a["end_time"] <= b["start_time"], "no two clips share a moment"


def test_no_more_than_asked_and_nothing_from_nothing():
    assert len(ps.propose_shorts(INTERVIEW, count=1, clip_sec=30)) == 1
    assert ps.propose_shorts([], count=5, clip_sec=30) == []
    assert ps.propose_shorts(None) == []


# ---- the server -------------------------------------------------------------------

@pytest.fixture
def served(app_mod, tmp_path, monkeypatch):
    jid = "6" * 32
    state = {"jid": jid, "dir": tmp_path, "prompts": [], "down": False}

    def model(prompt):
        state["prompts"].append(prompt)
        if state["down"]:
            raise RuntimeError("GEMINI_API_KEY is not set")
        return {"clips": [{"start_time": 7.2, "end_time": 37.0, "hook_quote": "I started",
                           "title": "How it started", "reason": "a clear story",
                           "viral_score": 80}]}

    monkeypatch.setattr(app_mod, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "_gemini_generate_clip_suggestions", model)
    monkeypatch.setattr(app_mod, "_job_clip_brief", lambda j: None)
    monkeypatch.setattr(app_mod, "_text_llm_available", lambda: False)
    app_mod.jobs[jid] = {"status": "awaiting_edit", "filename": "IMG_4432.mp4",
                         "words": INTERVIEW}
    state["client"] = app_mod.app.test_client()
    yield state
    app_mod.jobs.pop(jid, None)


def _ask(state, **body):
    r = state["client"].post("/suggest-clips", json={
        "job_id": state["jid"], "target_durations": [30], "num_clips": 3, **body})
    return r.status_code, r.get_json()


def test_the_model_is_told_who_is_in_it_and_what_the_editor_wants(served):
    served["client"].post("/suggest-path/choose",
                          json={"template": "shorts", "job_ids": [served["jid"]]})
    code, got = _ask(served, purpose="moments where she talks about the members")
    assert code == 200 and got["source"] == "model" and got["warning"] is None
    prompt = served["prompts"][0]
    assert "PEOPLE IN THIS VIDEO" in prompt and "Monique Kai" in prompt
    assert "HOW THIS KIND OF VIDEO IS EDITED (Short clips)" in prompt
    assert "WHAT THE EDITOR IS LOOKING FOR" in prompt and "about the members" in prompt


def test_each_clip_says_who_is_talking_in_it(served):
    code, got = _ask(served)
    assert code == 200 and got["clips"][0]["who"] == ["Monique Kai"]


def test_what_the_video_was_found_to_be_picks_the_rubric(app_mod, served):
    code, got = _ask(served)
    assert got["format"] == "auto" and got["format_from"] == "auto"
    app_mod._path_verdict_path(served["jid"]).write_text(json.dumps(
        {"version": ps.VERSION, "verdict": {"kind": "interview"}}))
    code, got = _ask(served)
    assert got["format"] == "interview" and got["format_from"] == "analysis"
    code, got = _ask(served, format="comedy")
    assert got["format"] == "comedy" and got["format_from"] == "asked", "a choice is a choice"


def test_with_no_model_clips_still_come_from_the_words_and_say_so(served):
    served["down"] = True
    code, got = _ask(served)
    assert code == 200, got
    assert got["source"] == "rules" and "GEMINI_API_KEY" in got["warning"]
    assert len(got["clips"]) == 3
    assert all(c["title"].endswith("?") for c in got["clips"])
    assert all(c["who"] == ["Monique Kai"] for c in got["clips"])


def test_more_options_without_a_model_does_not_offer_the_same_answers(served):
    served["down"] = True
    _, first = _ask(served, num_clips=1)
    shown = [[c["start_time"], c["end_time"]] for c in first["clips"]]
    _, second = _ask(served, num_clips=1, avoid_ranges=shown)
    assert second["clips"] and second["clips"][0]["start_time"] != first["clips"][0]["start_time"]


# ---- the page ---------------------------------------------------------------------

JS = (BURNER / "static" / "app.js").read_text(encoding="utf-8")


def test_taking_the_shorts_path_proposes_the_clips_on_arrival():
    assert 'if (key === "shorts") _tplProposeShorts(jobId, cfg);' in JS
    start = JS.index("function _tplProposeShorts(")
    block = JS[start:JS.index("\nfunction ", start + 10)]
    assert "_hlAsked = { job_id: jobId, count: count, clip_sec: clipSec }" in block
    assert "_runFindHighlights({ avoid: [] })" in block


def test_the_search_sends_the_numbers_and_the_brief_that_were_asked_for():
    start = JS.index("async function _runFindHighlights(")
    block = JS[start:JS.index("\nif (hlFindBtn)", start)]
    assert "asked ? [asked.clip_sec]" in block and "asked ? asked.count" in block
    assert "purpose: asked ? _hlPurpose" in block
    assert 'data.source === "rules"' in block, "and says when the AI was not the one choosing"
