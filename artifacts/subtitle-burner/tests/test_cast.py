"""Who is in the video: names out of the words, attached to the right voice.

The transcript is where names are. These tests hold the two things that
matter about reading them: a name is only taken from a phrase that
introduces a person, and nothing -- rule or model -- can put a name on
screen that was never said.
"""
import sys
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BURNER))

import cast  # noqa: E402


def W(text, t0=0.0):
    """Words from a line. '@SPEAKER_01' switches the voice from there on."""
    out, t, spk = [], t0, ""
    for tok in text.split():
        if tok.startswith("@"):
            spk = tok[1:]
            continue
        w = {"word": tok, "start": round(t, 2), "end": round(t + 0.25, 2)}
        if spk:
            w["speaker"] = spk
        out.append(w)
        t += 0.3
    return out


def names(text):
    return [(h["name"], h["kind"]) for h in cast.find_introductions(W(text))]


# ---- reading introductions --------------------------------------------------

@pytest.mark.parametrize("line, want", [
    ("You know, I'm here with Monique Kai and what type of pages do you have?",
     [("Monique Kai", "other")]),
    ("Hey everybody, my name is Dre, I'm the founder of Onyx Tennis.", [("Dre", "self")]),
    ("Today I'm joined by my good friend Coach Dre from the Newark Run Club.",
     [("Coach Dre", "other")]),
    ("I'm sitting down with Maria de la Cruz. Maria, thanks for coming.",
     [("Maria de la Cruz", "other")]),
    ("What's up it's your girl Ada and today we're talking to Tunde.",
     [("Ada", "self"), ("Tunde", "other")]),
    ("I have Ms. Carla Reyes here, the owner of Sip and Paint.", [("Carla Reyes", "other")]),
    ("I'm Monique and I run the club.", [("Monique", "self")]),
])
def test_an_introduction_gives_a_name(line, want):
    assert names(line) == want


@pytest.mark.parametrize("line", [
    "I'm so excited to be here. I'm American and I'm Black and I'm from Newark.",
    "We have a lot of people here today. We got Newark in the building.",
    "Welcome back to the channel. Welcome to Newark.",
    "This is the best day. I am really happy. I'm Excited.",
    "I'm Newark born and raised, and I love Instagram.",
    "We talked about Serena Williams and what Nike did for tennis.",
])
def test_a_capital_letter_is_not_a_person(line):
    assert names(line) == []


def test_what_they_do_is_read_from_the_same_sentence():
    hit = cast.find_introductions(W("My name is Dre, I'm the founder of Onyx Tennis."))[0]
    assert hit["title"] == "Founder, Onyx Tennis"
    hit = cast.find_introductions(W("I'm joined by Coach Dre from the Newark Run Club. Welcome!"))[0]
    assert hit["title"] == "Newark Run Club"
    assert "joined by Coach Dre" in hit["quote"]


# ---- names onto voices ------------------------------------------------------

CHAT = ("@SPEAKER_00 You know, I'm here with Monique Kai and what type of pages do you have? "
        "@SPEAKER_01 You can find me on Onyx Tennis and the run club we started last spring. "
        "@SPEAKER_00 That is amazing, how many members joined? "
        "@SPEAKER_01 About two hundred in the first month honestly.")


def test_the_person_introduced_is_the_other_voice():
    c = cast.build(W(CHAT))
    assert c["speaker_names"] == {"SPEAKER_01": "Monique Kai"}, \
        "the name went on the voice that said it"
    assert c["host_speaker"] == "SPEAKER_00"
    p = c["people"][0]
    assert (p["role"], p["speaker"]) == ("guest", "SPEAKER_01")
    assert p["first_speaks_at"] == pytest.approx(4.5, abs=0.4)
    assert c["featured"] == "Monique Kai"


def test_someone_who_names_themselves_is_that_voice():
    c = cast.build(W("@SPEAKER_00 Hey, my name is Dre, and I'm here with Monique Kai. "
                     "@SPEAKER_01 Thank you so much for having me today."))
    assert c["speaker_names"] == {"SPEAKER_00": "Dre", "SPEAKER_01": "Monique Kai"}
    roles = {p["name"]: p["role"] for p in c["people"]}
    assert roles == {"Dre": "host", "Monique Kai": "guest"}
    assert c["featured"] == "Monique Kai", "the plate is for the guest, not the host"


def test_with_three_voices_the_guest_is_whoever_answers():
    c = cast.build(W("@SPEAKER_00 I'm here with Monique Kai, how are you? "
                     "@SPEAKER_02 I'm doing great, thank you for asking me. "
                     "@SPEAKER_01 And I'm just the camera guy over here honestly."))
    assert c["speaker_names"].get("SPEAKER_02") == "Monique Kai"


def test_without_a_speaker_analysis_there_is_a_name_but_no_voice():
    c = cast.build(W("I'm here with Monique Kai and what do you do?"))
    assert c["people"][0]["name"] == "Monique Kai"
    assert c["speaker_names"] == {} and c["count"]["heard"] is None


def test_a_fuller_name_replaces_a_first_name():
    c = cast.build(W("I'm here with Monique. Please welcome Monique Kai, everybody."))
    assert [p["name"] for p in c["people"]] == ["Monique Kai"]


# ---- how many people ---------------------------------------------------------

def test_the_counts_are_shown_side_by_side_not_averaged():
    brief = {"people": [{"role_guess": "host"}, {"role_guess": "guest"},
                        {"role_guess": "bystander"}]}
    c = cast.build(W(CHAT), brief=brief)
    assert c["count"] == {"seen": 2, "heard": 2, "named": 1, "best": 2, "note": ""}


def test_a_voice_with_nobody_to_match_it_is_said():
    c = cast.build(W(CHAT), brief={"people": [{"role_guess": "subject"}]})
    assert c["count"]["seen"] == 1 and c["count"]["heard"] == 2
    assert "off camera" in c["count"]["note"]


def test_a_stray_fragment_of_a_voice_is_not_a_person():
    words = W(CHAT) + W("@SPEAKER_05 yeah", t0=40.0)
    assert cast.voices(words) == ["SPEAKER_00", "SPEAKER_01"] or \
        sorted(cast.voices(words)) == ["SPEAKER_00", "SPEAKER_01"]


# ---- a model's help ----------------------------------------------------------

def test_a_model_cannot_add_a_name_that_was_never_said():
    raw = {"people": [
        {"name": "Monique Kai", "role": "guest", "title": "runs Onyx Tennis", "quote": "here with"},
        {"name": "Serena Williams", "role": "guest"},
        {"name": "", "role": "host"},
        "not a person",
    ]}
    got = cast.normalize_model_people(raw, W(CHAT))
    assert [p["name"] for p in got] == ["Monique Kai"]
    assert got[0]["title"] == "", "a title in words the video never used was kept"
    assert cast.normalize_model_people({"people": "Monique"}, W(CHAT)) == []
    assert cast.normalize_model_people(None, W(CHAT)) == []


def test_a_name_only_the_model_found_is_flagged_not_trusted():
    words = W("@SPEAKER_00 So Tunde tell me about the academy. "
              "@SPEAKER_01 Sure, we opened it three years ago in Lagos.")
    model = cast.normalize_model_people(
        {"people": [{"name": "Tunde", "role": "guest"}]}, words)
    c = cast.build(words, model_people=model)
    p = c["people"][0]
    assert p["name"] == "Tunde" and p["sure"] is False and p["source"] == "model"
    assert c["speaker_names"] == {}, "an uncertain name was put on a voice"
    assert "(less certain)" in cast.as_prompt_text(c)


def test_a_typed_name_outranks_everything_read():
    c = cast.build(W(CHAT), main_name="  Monique  Kai-Brown ")
    assert c["featured"] == "Monique Kai-Brown" and c["typed"] == "Monique Kai-Brown"
    assert "named by the editor" in cast.as_prompt_text(c)


def test_nobody_named_adds_nothing_to_a_prompt():
    assert cast.as_prompt_text(cast.build(W("Welcome back to the channel."))) == ""
    assert cast.as_prompt_text(None) == ""


# ---- the server --------------------------------------------------------------

@pytest.fixture
def served(app_mod, tmp_path, monkeypatch):
    jid = "9" * 32
    state = {"jid": jid, "asked": 0, "answer": {"people": []}, "dir": tmp_path}

    def model(prompt, **kw):
        state["asked"] += 1
        state["prompt"] = prompt
        if state["answer"] is None:
            raise RuntimeError("model is down")
        return state["answer"]

    monkeypatch.setattr(app_mod, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "_llm_json", model)
    monkeypatch.setattr(app_mod, "_text_llm_available", lambda: True)
    monkeypatch.setattr(app_mod, "_job_clip_brief", lambda j: None)
    app_mod.jobs[jid] = {"status": "awaiting_edit", "filename": "IMG_4432.mp4",
                         "words": W(CHAT)}
    state["client"] = app_mod.app.test_client()
    yield state
    app_mod.jobs.pop(jid, None)


def test_the_cast_is_made_once_and_the_model_is_not_asked_again(app_mod, served):
    c, jid = served["client"], served["jid"]
    body = c.post(f"/cast/{jid}", json={}).get_json()["cast"]
    assert body["featured"] == "Monique Kai"
    assert body["speaker_names"] == {"SPEAKER_01": "Monique Kai"}
    assert "signature" not in body, "bookkeeping reached the page"
    assert "Monique Kai" in served["prompt"]
    c.post(f"/cast/{jid}", json={})
    assert served["asked"] == 1
    c.post(f"/cast/{jid}", json={"force": True})
    assert served["asked"] == 2
    assert c.get(f"/cast/{jid}").get_json()["cast"]["featured"] == "Monique Kai"
    assert served["asked"] == 2, "reading the cast called the model"


def test_a_model_that_is_down_still_leaves_the_names_the_rules_found(served):
    served["answer"] = None
    body = served["client"].post(f"/cast/{served['jid']}", json={}).get_json()["cast"]
    assert body["featured"] == "Monique Kai" and body["used_model"] is False


def test_a_typed_name_is_kept_and_can_be_cleared(app_mod, served):
    c, jid = served["client"], served["jid"]
    c.post(f"/cast/{jid}", json={"main_name": "Monique K."})
    assert app_mod._featured_name(jid) == "Monique K."
    c.post(f"/cast/{jid}", json={})
    assert app_mod._featured_name(jid) == "Monique K.", "looking again forgot the typed name"
    c.post(f"/cast/{jid}", json={"main_name": ""})
    assert app_mod._featured_name(jid) == "Monique Kai"


def test_relabelled_voices_are_read_again_without_the_model(app_mod, served):
    c, jid = served["client"], served["jid"]
    c.post(f"/cast/{jid}", json={})
    # The speaker analysis ran again and swapped the numbers round.
    swap = {"SPEAKER_00": "SPEAKER_01", "SPEAKER_01": "SPEAKER_00"}
    app_mod.jobs[jid]["words"] = [dict(w, speaker=swap[w["speaker"]]) for w in W(CHAT)]
    now = app_mod._job_cast(jid)
    assert now["speaker_names"] == {"SPEAKER_00": "Monique Kai"}
    assert served["asked"] == 1


def test_the_ai_is_told_who_is_in_the_clip(app_mod, served):
    text = app_mod._transcript_with_brief(served["jid"], "[00:00] You know, I'm here with")
    assert text.startswith("PEOPLE IN THIS VIDEO")
    assert "Monique Kai — guest" in text
    assert text.endswith("SPOKEN WORDS:\n[00:00] You know, I'm here with")


def test_a_clip_with_nobody_named_gets_the_prompt_it_always_got(app_mod, served):
    app_mod.jobs[served["jid"]]["words"] = W("Welcome back to the channel everybody.")
    assert app_mod._transcript_with_brief(served["jid"], "[00:00] Welcome") == "[00:00] Welcome"


def test_unknown_jobs_are_refused(served):
    assert served["client"].get("/cast/" + "f" * 32).status_code == 404
    assert served["client"].post("/cast/" + "f" * 32, json={}).status_code == 404


# ---- the page ----------------------------------------------------------------

APP_JS = (BURNER / "static" / "app.js").read_text(encoding="utf-8")
TIMELINE_JS = (BURNER / "static" / "timeline.js").read_text(encoding="utf-8")


def test_a_name_from_the_video_beats_a_role_but_not_a_typed_name():
    block = TIMELINE_JS.split("data.stats.speaker_names_found")[1].split("scheduleSave()")[0]
    assert 'have === "Interviewer" || have === "Guest"' in block
    assert "(!have || wasRole)" in block
    assert block.index("found[id]") < block.index("info.role"), \
        "roles are written before the names, so the names never land"


def test_who_is_this_is_filled_in_and_then_actually_used():
    files = APP_JS.split("function _tplRenderFileList()")[1].split("\nfunction ")[0]
    assert "_castNames[f.job_id]" in files and "sp.value = f.who" in files
    build = APP_JS.split("async function runTemplateBuild()")[1].split("\nfunction ")[0]
    assert '"/cast/" + id' in build and "main_name: name" in build
    label = APP_JS.split("function _sourceLabelForJob(jobId, fallback)")[1].split("\nfunction ")[0]
    assert "_castNames[jobId]" in label
