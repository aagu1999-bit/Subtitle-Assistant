"""The clip brief: a few frames in, one broad checked answer out.

Planning read the transcript and nothing else, and the only vision call
answered {"issues": [...]} about a finished export. The brief is the wider
answer about the SOURCE -- and because other tools act on it, what the
model says is held to a schema before anything is stored.
"""
import json
import sys
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BURNER))

import clip_brief  # noqa: E402

TIMES = [0.5, 12.0, 29.5]

GOOD = {
    "summary": "Two people talk across a desk. A laptop is open between them.",
    "format": "interview", "visual_variety": "few_setups", "energy": "medium",
    "setting": {"place": "home office", "indoor": True, "lighting": "soft",
                "background": "bookshelf and a plant", "background_busy": False},
    "camera": {"framing": "medium", "angle": "eye_level", "movement": "static",
               "orientation": "horizontal", "issues": ["slightly soft focus"]},
    "people": [
        {"id": "A", "look": "green jumper, curly hair", "position": "left",
         "role_guess": "host", "looks_at_camera": False, "energy": "medium",
         "gestures": True, "holding": ["microphone"]},
        {"id": "B", "look": "grey shirt, glasses", "position": "right",
         "role_guess": "guest", "looks_at_camera": False, "energy": "high"},
    ],
    "objects": ["laptop", "microphone", "mug"],
    "screen_content": {"present": False},
    "on_screen_text": [{"text": "EPISODE 12", "kind": "title", "where": "top_left"}],
    "existing_graphics": ["watermark"],
    "brands_visible": ["Shure"],
    "palette": {"colors": ["#2b3a44", "c8a27a"], "mood": "warm", "brightness": "mid"},
    "free_space": ["top", "bottom", "top_left"],
    "cautions": ["another brand's logo is readable"],
    "frames": [
        {"t": 0.5, "shot": "wide", "what": "Both at the desk.", "people": ["A", "B"],
         "speaking": "A", "faces_in": ["left", "right"], "text_in": ["top_left"],
         "eyes_open": True, "sharp": True, "strong_still": True},
        {"t": 12.1, "shot": "close", "what": "The guest laughs.", "people": ["B"],
         "speaking": "B", "faces_in": ["center"], "eyes_open": False, "sharp": True},
        {"t": 29.5, "shot": "medium", "what": "The host points at the laptop.",
         "people": ["A"], "faces_in": ["left"], "sharp": False},
    ],
}


# ---- which frames -----------------------------------------------------------

def test_only_a_handful_of_frames_whatever_the_length():
    for duration in (8, 60, 600, 7200):
        times = clip_brief.frame_times(duration, [duration * i / 400 for i in range(1, 400)])
        assert 1 <= len(times) <= clip_brief.MAX_FRAMES
        assert all(0 < t < duration for t in times)


def test_the_opening_and_the_end_are_always_looked_at():
    times = clip_brief.frame_times(120, [30, 60, 90])
    assert times[0] <= 0.5 and times[-1] >= 119.5


def test_frames_land_in_the_middle_of_shots_not_on_the_cuts():
    cuts = [10.0, 40.0, 45.0]
    times = clip_brief.frame_times(100, cuts)
    assert 25.0 in times and 72.5 in times, "the two longest shots were not sampled"
    assert all(abs(t - c) > 1.0 for t in times for c in cuts)


def test_with_no_cuts_the_frames_are_spread_out():
    times = clip_brief.frame_times(80, [])
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert len(times) >= 6 and min(gaps) >= clip_brief.MIN_GAP_S


def test_a_clip_with_no_length_gets_no_frames():
    assert clip_brief.frame_times(0) == []


# ---- the question -----------------------------------------------------------

def test_the_prompt_asks_for_every_key_the_gate_keeps():
    prompt = clip_brief.build_prompt(TIMES, duration=30)
    kept = clip_brief.normalize(GOOD, TIMES)
    for key in kept:
        if key in ("version", "frames_sampled"):
            continue
        assert f'"{key}"' in prompt, f"{key} is stored but never asked for"


def test_the_prompt_forbids_guessing_who_someone_is():
    prompt = clip_brief.build_prompt(TIMES, duration=30)
    assert "Do not guess a person's name" in prompt
    assert "sample, not the whole thing" in prompt


# ---- the gate ---------------------------------------------------------------

def test_a_full_answer_survives_and_is_json():
    b = clip_brief.normalize(GOOD, TIMES)
    json.dumps(b)
    assert b["format"] == "interview" and len(b["people"]) == 2
    assert b["setting"]["indoor"] is True and b["setting"]["background_busy"] is False
    assert b["palette"]["colors"] == ["#2B3A44", "#C8A27A"]
    assert b["on_screen_text"][0] == {"text": "EPISODE 12", "kind": "title", "where": "top_left"}
    assert [f["t"] for f in b["frames"]] == TIMES, "12.1 was not matched to the frame sent at 12.0"
    assert b["frames_sampled"] == 3


def test_a_value_outside_its_list_is_dropped_not_stored():
    b = clip_brief.normalize({**GOOD, "format": "cinematic masterpiece",
                              "energy": "through the roof",
                              "camera": {"framing": "dutch tilt"}}, TIMES)
    assert "format" not in b and "energy" not in b and "camera" not in b


def test_keys_nobody_asked_for_are_dropped():
    b = clip_brief.normalize({**GOOD, "recommended_edits": ["cut at 12s"],
                              "identity": "a famous person"}, TIMES)
    assert "recommended_edits" not in b and "identity" not in b


def test_a_frame_time_the_model_made_up_is_thrown_away():
    frames = GOOD["frames"] + [{"t": 55.0, "shot": "wide", "what": "Invented."}]
    b = clip_brief.normalize({**GOOD, "frames": frames}, TIMES)
    assert [f["t"] for f in b["frames"]] == TIMES


def test_a_frame_cannot_name_a_person_who_was_not_listed():
    frames = [{"t": 0.5, "people": ["A", "Z"], "speaking": "Z"}]
    b = clip_brief.normalize({**GOOD, "frames": frames}, TIMES)
    assert b["frames"][0]["people"] == ["A"] and "speaking" not in b["frames"][0]


def test_free_space_the_frames_contradict_is_not_free():
    """The model called top_left free and also reported text there."""
    b = clip_brief.normalize(GOOD, TIMES)
    assert b["free_space"] == ["top", "bottom"]


def test_text_and_lists_are_capped():
    b = clip_brief.normalize({**GOOD, "summary": "x" * 5000,
                              "objects": [f"thing {i}" for i in range(80)],
                              "people": [{"id": chr(65 + i)} for i in range(20)]}, TIMES)
    assert len(b["summary"]) == 400 and len(b["objects"]) == 12 and len(b["people"]) == 6


@pytest.mark.parametrize("junk", [None, [], "a string", 7, {"frames": "no"},
                                  {"people": [1, "x", None], "frames": [None, {"t": "soon"}]}])
def test_rubbish_becomes_an_empty_brief_rather_than_a_crash(junk):
    b = clip_brief.normalize(junk, TIMES)
    assert b["people"] == [] and b["frames"] == []
    assert clip_brief.as_prompt_text(b) == "", "an empty brief was written into a prompt"


def test_nobody_on_screen_is_recorded_as_a_fact():
    b = clip_brief.normalize({**GOOD, "people": []}, TIMES)
    assert b["people"] == []
    assert "nobody is on screen" in clip_brief.as_prompt_text(b)


# ---- faces come from the detector -------------------------------------------

def test_a_measured_face_overrules_the_models_free_space():
    b = clip_brief.normalize(GOOD, TIMES)
    merged = clip_brief.merge_faces(b, {0.5: [{"x0": 0.4, "y0": 0.05, "x1": 0.6, "y1": 0.3}],
                                        12.0: [], 29.5: []})
    assert merged["faces_measured"] is True
    assert "top" not in merged["free_space"] and "bottom" in merged["free_space"]
    assert merged["frames"][0]["face_boxes"][0]["x0"] == 0.4


def test_without_a_detector_the_brief_says_so():
    merged = clip_brief.merge_faces(clip_brief.normalize(GOOD, TIMES), {})
    assert merged["faces_measured"] is False
    assert "face_boxes" not in merged["frames"][0]


def test_a_box_maps_onto_the_grid():
    assert clip_brief.cells_of_box({"x0": 0.0, "y0": 0.0, "x1": 0.2, "y1": 0.2}) == ["top_left"]
    assert set(clip_brief.cells_of_box({"x0": 0.3, "y0": 0.3, "x1": 0.7, "y1": 0.7})) == set(clip_brief.CELLS)


# ---- what other tools read --------------------------------------------------

def test_the_prompt_block_carries_what_a_planner_needs():
    text = clip_brief.as_prompt_text(clip_brief.normalize(GOOD, TIMES))
    for needle in ("not the whole video", "format interview", "A (green jumper",
                   "in shot: laptop", "EPISODE 12", "room for a graphic: top, bottom",
                   "[00:00] wide", "strong opening image", "eyes closed", "blurry"):
        assert needle in text, f"missing from the block: {needle}"


def test_a_piece_of_the_clip_gets_its_own_frames_on_its_own_clock():
    """A clip cut from 10s to 20s counts from zero; the frame at 12s is its 2s."""
    brief = clip_brief.normalize(GOOD, TIMES)
    text = clip_brief.as_prompt_text(brief, span=(10.0, 20.0), shift=10.0)
    assert "[00:02] close" in text
    assert "[00:00] wide" not in text and "[00:29]" not in text and "[00:19]" not in text
    assert "A (green jumper" in text, "what is true of the whole clip was dropped"


# ---- the app ----------------------------------------------------------------

@pytest.fixture
def briefed(app_mod, monkeypatch, tmp_path):
    """A job with a video file, a stubbed frame grab and a stubbed model."""
    seen = {"calls": 0}
    jid = "briefjob1"
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"\0" * 64)

    def frames(path, times, out_dir, stem, ffmpeg="ffmpeg", width=360):
        seen["times"], seen["width"] = list(times), width
        out = []
        for i, t in enumerate(times):
            f = Path(out_dir) / f"{stem}_qa{i}.jpg"
            f.write_bytes(b"jpg")
            out.append({"t": t, "file": f.name, "path": f})
        return out

    def model(prompt, images):
        seen["calls"] += 1
        seen["prompt"], seen["images"] = prompt, images
        return {**GOOD, "frames": [{"t": t, "shot": "medium", "what": "Talking."}
                                   for t, _ in images]}

    monkeypatch.setattr(app_mod, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "find_video_path", lambda j: video)
    monkeypatch.setattr(app_mod, "_ffprobe_duration", lambda p: 100.0)
    monkeypatch.setattr(app_mod.qa, "extract_keyframes", frames)
    monkeypatch.setattr(app_mod.qa, "local_face_boxes", lambda p: [])
    monkeypatch.setattr(app_mod, "_gemini_vision_json", model)
    monkeypatch.setattr(app_mod, "_vision_llm_available", lambda: True)
    app_mod.jobs[jid] = {"status": "awaiting_edit", "shot_cuts": [10.0, 40.0, 45.0],
                         "words": [{"word": "Welcome", "start": 0.1, "end": 0.5},
                                   {"word": "back", "start": 0.5, "end": 0.8}]}
    seen["jid"] = jid
    yield seen
    app_mod.jobs.pop(jid, None)


def test_one_call_a_few_frames_then_it_is_kept(app_mod, briefed):
    jid = briefed["jid"]
    first = app_mod._make_clip_brief(jid)
    again = app_mod._make_clip_brief(jid)
    assert briefed["calls"] == 1 and first == again
    assert len(briefed["images"]) <= clip_brief.MAX_FRAMES
    assert 25.0 in briefed["times"], "the frames ignored the shot cuts"
    assert "Welcome back" in briefed["prompt"]
    assert first["job_id"] == jid and first["duration"] == 100.0
    assert not list(app_mod.CACHE_DIR.glob("*_qa*.jpg")), "the sampled frames were left behind"
    app_mod._make_clip_brief(jid, force=True)
    assert briefed["calls"] == 2


def test_reading_the_brief_never_makes_one(app_mod, briefed):
    assert app_mod._job_clip_brief(briefed["jid"]) is None
    assert briefed["calls"] == 0


def test_no_vision_model_means_no_brief_and_no_error_on_warm(app_mod, briefed, monkeypatch):
    monkeypatch.setattr(app_mod, "_vision_llm_available", lambda: False)
    app_mod._warm_clip_brief(briefed["jid"], wait_for_cuts=0)      # must not raise
    assert briefed["calls"] == 0
    with pytest.raises(RuntimeError):
        app_mod._make_clip_brief(briefed["jid"])


def test_the_warm_step_can_be_switched_off(app_mod, briefed, monkeypatch):
    monkeypatch.setattr(app_mod, "CLIP_BRIEF", False)
    app_mod._warm_clip_brief(briefed["jid"], wait_for_cuts=0)
    assert briefed["calls"] == 0


def test_a_model_failure_on_warm_is_swallowed(app_mod, briefed, monkeypatch):
    def boom(prompt, images):
        raise RuntimeError("rate limited")
    monkeypatch.setattr(app_mod, "_gemini_vision_json", boom)
    app_mod._warm_clip_brief(briefed["jid"], wait_for_cuts=0)
    assert app_mod._job_clip_brief(briefed["jid"]) is None


def test_a_planning_prompt_is_untouched_until_a_brief_exists(app_mod, briefed):
    jid = briefed["jid"]
    assert app_mod._transcript_with_brief(jid, "[00:00] Welcome back") == "[00:00] Welcome back"
    app_mod._make_clip_brief(jid)
    text = app_mod._transcript_with_brief(jid, "[00:00] Welcome back")
    assert text.startswith("WHAT IS ON SCREEN")
    assert text.endswith("SPOKEN WORDS:\n[00:00] Welcome back")


def test_the_endpoints(app_mod, briefed):
    client = app_mod.app.test_client()
    jid = briefed["jid"]
    assert client.get(f"/clip-brief/{jid}").get_json() == {"status": "none", "can_make": True}
    assert briefed["calls"] == 0, "a GET spent a model call"
    made = client.post(f"/clip-brief/{jid}", json={}).get_json()
    assert made["status"] == "ready" and made["brief"]["format"] == "interview"
    assert client.get(f"/clip-brief/{jid}").get_json()["brief"] == made["brief"]
    assert client.get("/clip-brief/nope").status_code == 404


def test_the_seeder_hands_the_brief_to_the_planner(app_mod, briefed, monkeypatch):
    """The call that plans effects for an edit is the one that needed eyes."""
    jid = briefed["jid"]
    app_mod.jobs[jid]["filename"] = "x.mp4"
    app_mod.jobs[jid]["words"] = [
        {"word": w, "start": i * 0.5, "end": i * 0.5 + 0.45}
        for i, w in enumerate("one two three four".split() * 12)]
    app_mod._make_clip_brief(jid)
    prompts = []

    def planner(prompt):
        prompts.append(prompt)
        return {"effects": [], "graphics": []}

    monkeypatch.setattr(app_mod, "_gemini_generate_clip_suggestions", planner)
    got = app_mod.app.test_client().post("/ai-edit-seed", json={
        "source_job_id": jid, "full_video": True, "insert_media": False}).get_json()
    assert prompts, f"the planner was never asked: {got}"
    assert "WHAT IS ON SCREEN" in prompts[0] and "SPOKEN WORDS:" in prompts[0]
