"""How each kind of video is edited: pace, look, and when a graphic belongs.

A profile is only worth having if three things hold. What a person changes
is kept and nothing else can be changed through it. The edit really does
follow it -- fewer moves when it says calm, no graphic a switched-off cue
would have placed. And a name only goes on screen from the people found in
the words, where they first speak.
"""
import json
import sys
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BURNER))

import cast  # noqa: E402
import edit_engine  # noqa: E402
import type_profile as tp  # noqa: E402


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


CHAT = ("@SPEAKER_00 You know, I'm here with Monique Kai and what type of pages do you have? "
        "@SPEAKER_01 So I run pages for small tennis clubs and I love it because every club "
        "is different and every club has a story worth telling. "
        "@SPEAKER_00 And how did that start? "
        "@SPEAKER_01 It started with one club asking me for a favour and then it grew.")


# ---- the profiles themselves --------------------------------------------------

def test_every_path_a_video_can_take_has_a_profile():
    import path_suggest
    assert set(tp.KEYS) == set(path_suggest.TEMPLATES)
    for key in tp.KEYS:
        p = tp.resolve(key)
        assert p["pace"] in tp.PACES and p["plate_who"] in tp.PLATE_WHO
        assert set(p["rules_on"]) <= set(tp.RULES) and p["notes"]


def test_a_video_nobody_chose_a_path_for_goes_by_what_it_looks_like():
    assert tp.key_for(None, "interview") == "interviews"
    assert tp.key_for(None, "talking_head") == "tocamera"
    assert tp.key_for("shorts", "interview") == "shorts", "the path taken wins"
    assert tp.key_for(None, "unknown") is None and tp.key_for(None, None) is None


def test_only_what_a_person_may_change_is_kept():
    got = tp.clean_changes({"pace": "calm", "pause_keep_s": "99", "graphics_per_min": -3,
                            "rules_on": ["stamp", "nonsense", "punch_in"],
                            "label": "Hacked", "format": "comedy", "plate_who": "nobody"})
    assert got == {"pace": "calm", "pause_keep_s": 3.0, "graphics_per_min": 0.0,
                   "rules_on": ["punch_in", "stamp"]}


def test_changes_lie_over_the_defaults_and_are_listed():
    base = tp.resolve("interviews")
    assert base["changed"] == []
    mine = tp.resolve("interviews", {"pace": "calm", "plate_who": "everyone"})
    assert mine["pace"] == "calm" and mine["label"] == "Interview"
    assert mine["changed"] == ["pace"], "saying the default again is not a change"
    assert tp.resolve("no-such-kind") is None


def test_a_switched_off_cue_takes_its_graphics_with_it():
    p = tp.resolve("interviews")
    assert tp.allows(p, "punch") and tp.allows(p, "look:backdrop-word")
    assert not tp.allows(p, "device:counter") and not tp.allows(p, "broll")
    off = tp.resolve("interviews", {"rules_on": ["name_plate"]})
    assert not tp.allows(off, "punch")
    assert tp.allows(p, "look:something-new"), "a look no cue speaks for stays allowed"
    assert tp.allows(None, "broll"), "no profile, no opinion"


def test_the_prompt_says_the_pace_and_only_the_cues_that_are_on():
    text = tp.as_prompt_text(tp.resolve("interviews"))
    assert "HOW THIS KIND OF VIDEO IS EDITED (Interview)" in text
    assert "Lean in:" in text and "Number:" not in text
    assert "Not used in this kind of video:" in text and "number" in text
    assert "Do not add one" in text, "name plates are placed by rule, not by the model"
    assert tp.as_prompt_text(None) == ""


# ---- where a name goes ---------------------------------------------------------

def test_a_name_goes_up_when_its_person_first_speaks():
    words = W(CHAT)
    people = cast.build(words)
    plates = tp.name_plates(tp.resolve("interviews"), people, words, 0.0, words[-1]["end"])
    assert [p["name"] for p in plates] == ["Monique Kai"]
    first = next(w for w in words if w.get("speaker") == "SPEAKER_01")
    assert plates[0]["how"] == "first speaks"
    assert abs(plates[0]["at"] - (first["start"] + 0.3)) < 0.05


def test_without_voices_it_goes_up_as_the_name_is_said():
    words = [dict(w) for w in W(CHAT)]
    for w in words:
        w.pop("speaker", None)
    people = cast.build(words)
    plates = tp.name_plates(tp.resolve("interviews"), people, words, 0.0, words[-1]["end"])
    assert len(plates) == 1 and plates[0]["how"] == "name is said"
    said = next(w for w in words if w["word"] == "Monique")
    assert abs(plates[0]["at"] - (said["start"] + 0.3)) < 0.05


def test_a_piece_cut_from_later_still_names_its_main_person():
    words = [dict(w) for w in W(CHAT)]
    for w in words:
        w.pop("speaker", None)
    people = cast.build(words)
    t_in = words[-12]["start"]
    plates = tp.name_plates(tp.resolve("shorts"), people, words, t_in, words[-1]["end"])
    assert [p["how"] for p in plates] == ["top of the piece"]
    assert t_in <= plates[0]["at"] <= t_in + 1.0


def test_with_voices_a_piece_names_whoever_speaks_in_it():
    words = W(CHAT)
    people = cast.build(words)
    answer = [w for w in words if w.get("speaker") == "SPEAKER_01"]
    t_in = answer[-10]["start"]
    plates = tp.name_plates(tp.resolve("interviews"), people, words, t_in, words[-1]["end"])
    assert [p["name"] for p in plates] == ["Monique Kai"]
    assert plates[0]["at"] >= t_in


def test_no_plate_when_the_cue_is_off_or_nobody_is_named():
    words = W(CHAT)
    people = cast.build(words)
    off = tp.resolve("interviews", {"rules_on": ["punch_in"]})
    assert tp.name_plates(off, people, words, 0.0, 60.0) == []
    nobody = W("@SPEAKER_00 so what do you do here? @SPEAKER_01 I fix bikes mostly.")
    assert tp.name_plates(tp.resolve("interviews"), cast.build(nobody), nobody, 0.0, 9.0) == []
    assert tp.name_plates(None, people, words, 0.0, 60.0) == []


def test_guests_only_leaves_the_host_off():
    words = W("@SPEAKER_00 Hi my name is Dana Cole and I'm here with Monique Kai today. "
              "@SPEAKER_01 Thanks for having me, it is good to be here with you.")
    people = cast.build(words)
    everyone = tp.name_plates(tp.resolve("interviews"), people, words, 0.0, 20.0)
    guests = tp.name_plates(tp.resolve("interviews", {"plate_who": "guests"}),
                            people, words, 0.0, 20.0)
    assert {p["name"] for p in everyone} == {"Dana Cole", "Monique Kai"}
    assert [p["name"] for p in guests] == ["Monique Kai"]
    assert everyone[1]["at"] - everyone[0]["at"] >= tp.PLATE_GAP - 0.01, "never two at once"


# ---- the planner follows it ------------------------------------------------------

TALK = W("Here is the one thing nobody tells you about pricing. "
         "We raised prices by 40 percent and lost nobody. "
         "First you list the costs, second you add margin, third you test it. "
         "The point is simple and it matters more than anything else you do. " * 3)


def test_a_calm_profile_places_fewer_things_than_a_lively_one():
    end = TALK[-1]["end"]

    def placed(scale):
        plan = edit_engine.plan_edit(TALK, 0.0, end, "med", pace_scale=scale)
        return sum(1 for r in plan["structure"]["spans"] if r["treatment"] != "none")

    assert placed(tp.PACES["calm"]) <= placed(1.0) <= placed(tp.PACES["lively"])
    assert placed(tp.PACES["calm"]) < placed(tp.PACES["lively"])


def test_the_planner_never_uses_what_the_profile_switched_off():
    end = TALK[-1]["end"]
    prof = tp.resolve("tocamera", {"rules_on": ["big_word"]})
    plan = edit_engine.plan_edit(TALK, 0.0, end, "high",
                                 allowed=lambda k: tp.allows(prof, k))
    used = {r["treatment"] for r in plan["structure"]["spans"]} - {"none"}
    assert used, "something should still be placed"
    assert all(tp.allows(prof, k) for k in used), used
    assert "punch" not in used and "broll" not in used


# ---- the server ------------------------------------------------------------------

@pytest.fixture
def served(app_mod, tmp_path, monkeypatch):
    jid = "7" * 32
    state = {"jid": jid, "dir": tmp_path, "made": [], "prompts": [], "fail": False}

    def animation(description, timeline, duration=None, freehand=True, photos=None,
                  content=None):
        if state["fail"]:
            raise RuntimeError("no renderer here")
        state["made"].append({"look": description, "content": dict(content or {})})
        return {"asset_id": "a" * 32, "duration": duration or 4.0,
                "box": {"x": 0.05, "y": 0.72, "w": 0.9, "h": 0.2},
                "device": {"kind": "animation", "description": description,
                           "content": dict(content or {})}}

    def planner(prompt):
        state["prompts"].append(prompt)
        return {"effects": [], "graphics": []}

    monkeypatch.setattr(app_mod, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "_make_animation", animation)
    monkeypatch.setattr(app_mod, "_gemini_generate_clip_suggestions", planner)
    monkeypatch.setattr(app_mod, "_job_clip_brief", lambda j: None)
    monkeypatch.setattr(app_mod, "_text_llm_available", lambda: False)
    app_mod.jobs[jid] = {"status": "awaiting_edit", "filename": "IMG_4432.mp4",
                         "words": W(CHAT)}
    state["client"] = app_mod.app.test_client()
    yield state
    app_mod.jobs.pop(jid, None)


def _take(state, template):
    r = state["client"].post("/suggest-path/choose",
                             json={"template": template, "job_ids": [state["jid"]]})
    assert r.status_code == 200, r.get_json()


def test_the_page_gets_every_profile_with_its_choices(served):
    got = served["client"].get("/type-profiles").get_json()
    assert set(got["profiles"]) == set(tp.KEYS)
    interview = got["profiles"]["interviews"]
    assert interview["label"] == "Interview" and interview["changed"] == []
    assert [r["id"] for r in interview["rules"]] == list(tp.RULE_ORDER)
    assert got["plate_looks"][0]["look"] == tp.DEFAULT_PLATE_LOOK
    assert got["caption_looks"] and set(got["paces"]) == set(tp.PACES)


def test_a_change_is_kept_for_that_kind_only_and_can_be_undone(served):
    c = served["client"]
    r = c.post("/type-profiles/interviews", json={"pace": "calm", "label": "x"}).get_json()
    assert r["profile"]["pace"] == "calm" and r["profile"]["label"] == "Interview"
    c.post("/type-profiles/interviews", json={"rules_on": ["name_plate"]})
    again = c.get("/type-profiles").get_json()["profiles"]
    assert again["interviews"]["pace"] == "calm", "a second change does not undo the first"
    assert [r["id"] for r in again["interviews"]["rules"] if r["on"]] == ["name_plate"]
    assert again["tocamera"]["pace"] == "lively" and again["tocamera"]["changed"] == []
    stored = json.loads((served["dir"] / "type_profiles.json").read_text())
    assert set(stored) == {"interviews"}
    back = c.post("/type-profiles/interviews", json={"reset": True}).get_json()["profile"]
    assert back["pace"] == "steady" and back["changed"] == []
    assert c.post("/type-profiles/nope", json={}).status_code == 404


def test_a_video_is_edited_as_the_path_taken_for_it(app_mod, served):
    jid = served["jid"]
    assert app_mod._job_profile(jid) is None, "never looked at: no profile, the edit it always got"
    _take(served, "interviews")
    assert app_mod._job_profile(jid)["key"] == "interviews"
    _take(served, "shorts")
    assert app_mod._job_profile(jid)["key"] == "shorts"
    assert app_mod._job_profile(jid, "none") is None
    assert app_mod._job_profile(jid, "session")["key"] == "session"


def test_a_piece_cut_from_a_video_is_edited_like_the_video(app_mod, served):
    jid, child = served["jid"], "8" * 32
    _take(served, "interviews")
    app_mod.jobs[child] = {"status": "awaiting_edit", "filename": "piece.mp4", "words": []}
    try:
        (served["dir"] / f"{child}_from.json").write_text(
            json.dumps({"source": jid, "in": 12.0, "out": 30.0}))
        assert app_mod._job_origin(child) == (jid, 12.0)
        assert app_mod._job_profile(child)["key"] == "interviews"
        assert app_mod._job_origin(jid) == (jid, 0.0)
    finally:
        app_mod.jobs.pop(child, None)


def test_the_model_is_told_the_house_rules_only_once_a_path_is_taken(app_mod, served):
    jid = served["jid"]
    bare = app_mod._transcript_with_brief(jid, "hello there")
    assert "HOW THIS KIND OF VIDEO IS EDITED" not in bare
    _take(served, "interviews")
    told = app_mod._transcript_with_brief(jid, "hello there")
    assert "HOW THIS KIND OF VIDEO IS EDITED (Interview)" in told
    assert told.rstrip().endswith("SPOKEN WORDS:\nhello there")


def test_an_edit_puts_the_found_name_on_screen_where_its_person_first_speaks(app_mod, served):
    jid = served["jid"]
    _take(served, "interviews")
    got = served["client"].post("/ai-edit-seed", json={
        "source_job_id": jid, "full_video": True, "insert_media": False,
        "apply_cuts": False}).get_json()
    assert got.get("ok"), got
    assert served["made"] == [{"look": tp.DEFAULT_PLATE_LOOK, "content": {
        "personName": "Monique Kai", "title": "", "name": "Monique Kai", "role": ""}}]
    plates = [o for o in got["timeline"]["tracks"]["overlay"] if o.get("name_plate")]
    assert len(plates) == 1 and plates[0]["name_plate"]["name"] == "Monique Kai"
    first = next(w for w in app_mod.jobs[jid]["words"] if w.get("speaker") == "SPEAKER_01")
    assert abs(plates[0]["start"] - (first["start"] + 0.3)) < 0.05
    report = got["timeline"]["ai_edit"]["name_plates"]
    assert report == [{"name": "Monique Kai", "title": "", "how": "first speaks",
                       "placed": True, "at": plates[0]["start"],
                       "drawn_as": tp.DEFAULT_PLATE_LOOK}]
    assert got["timeline"]["ai_edit"]["profile"]["key"] == "interviews"
    assert "HOW THIS KIND OF VIDEO IS EDITED (Interview)" in served["prompts"][0]


def test_the_plate_wears_the_look_the_profile_names(served):
    _take(served, "interviews")
    served["client"].post("/type-profiles/interviews",
                          json={"plate_look": "clean bar lower third"})
    served["client"].post("/ai-edit-seed", json={
        "source_job_id": served["jid"], "full_video": True, "insert_media": False})
    assert served["made"][0]["look"] == "clean bar lower third"


def test_a_plate_that_cannot_be_animated_still_goes_up_as_plain_type(served):
    _take(served, "interviews")
    served["fail"] = True
    got = served["client"].post("/ai-edit-seed", json={
        "source_job_id": served["jid"], "full_video": True, "insert_media": False}).get_json()
    assert got.get("ok"), got
    row = got["timeline"]["ai_edit"]["name_plates"][0]
    assert row["placed"] is True and row["drawn_as"] == "plain text"
    assert "no renderer here" in row["why"], "and it says why it is plain"
    assert not [o for o in got["timeline"]["tracks"]["overlay"] if o.get("name_plate")]
    titles = [t for t in got["timeline"]["tracks"]["text"] if t.get("name_plate")]
    assert len(titles) == 1 and titles[0]["text"] == "Monique Kai"
    assert titles[0]["out"] - titles[0]["start"] == pytest.approx(4.0)
    assert titles[0]["y"] < 0.75, "clear of captions sitting low on the screen"


def test_switching_name_plates_off_for_a_kind_stops_them(served):
    _take(served, "interviews")
    served["client"].post("/type-profiles/interviews", json={"rules_on": ["punch_in"]})
    got = served["client"].post("/ai-edit-seed", json={
        "source_job_id": served["jid"], "full_video": True, "insert_media": False}).get_json()
    assert served["made"] == [] and "name_plates" not in got["timeline"]["ai_edit"]


def test_a_video_with_no_path_still_gets_the_names_that_were_found(served):
    got = served["client"].post("/ai-edit-seed", json={
        "source_job_id": served["jid"], "full_video": True, "insert_media": False}).get_json()
    assert [m["content"]["personName"] for m in served["made"]] == ["Monique Kai"]
    assert "profile" not in got["timeline"]["ai_edit"]
    assert "HOW THIS KIND OF VIDEO IS EDITED" not in served["prompts"][0]


def test_the_smart_edit_names_people_from_the_cast_not_from_the_hook(app_mod, served, monkeypatch):
    jid = served["jid"]
    _take(served, "interviews")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    got = served["client"].post("/ai-edit-seed", json={
        "source_job_id": jid, "full_video": True, "smart": True, "use_llm": False,
        "broll": False, "allow_generate": False}).get_json()
    assert got.get("ok"), got
    treatments = {r["treatment"] for r in got["plan"]["structure"]["spans"]}
    assert "look:lower-third" not in treatments, "the two-words-of-the-hook plate is gone"
    assert got["plan"]["structure"]["profile"] == "interviews"
    named = [m for m in served["made"] if m["content"].get("personName")]
    assert [m["content"]["personName"] for m in named] == ["Monique Kai"]
    assert got["timeline"]["ai_edit"]["name_plates"][0]["placed"] is True


def test_a_calm_kind_gets_a_smaller_budget_than_a_lively_one(app_mod, served, monkeypatch):
    seen = []
    real = app_mod._build_effect_suggestion_prompt

    def spy(transcript, total, max_effects, **kw):
        seen.append(max_effects)
        return real(transcript, total, max_effects, **kw)

    monkeypatch.setattr(app_mod, "_build_effect_suggestion_prompt", spy)
    for key in ("session", "shorts"):
        served["client"].post("/ai-edit-seed", json={
            "source_job_id": served["jid"], "full_video": True, "insert_media": False,
            "profile": key})
    assert seen[0] < seen[1], seen


# ---- the page ----------------------------------------------------------------------

JS = (BURNER / "static" / "app.js").read_text(encoding="utf-8")


def test_the_setup_window_shows_how_this_kind_is_edited():
    assert 'id="tplProfile"' in JS and "_tplShowProfile(_tplSetupKey)" in JS
    assert 'fetch("/type-profiles/" + key' in JS
    for field in ("pace", "pause_keep_s", "graphics_per_min", "caption_look",
                  "plate_who", "plate_look"):
        assert f'data-prof="{field}"' in JS, field
    assert "data-prof-rule" in JS and "data-prof-reset" in JS


def test_a_template_opened_by_hand_records_the_path_too():
    start = JS.index("async function runTemplateBuild()")
    block = JS[start:JS.index("\nfunction ", start + 10)]
    assert 'fetch("/suggest-path/choose"' in block and "if (!_tplSetupFrom)" in block
