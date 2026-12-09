"""Who says each line, asked of a model that can hear.

The voice analyser hears sound only. Over music it invents voices, and it
has no idea what is being said or who is on screen. The listening step
sends the clip itself to a model that takes sound, with the transcript as
numbered lines, and asks one thing: who says each line. The word times
stay the transcript's own. The voice analyser then runs once, as a second
opinion, and a line the two give to different people is marked to check.

Neither model can run here, so the replies are scripted. What is tested is
everything around them: the question, reading the answer, putting it on
the words, the cross-check, the fallbacks.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import speaker_listen as sl

BURNER = Path(__file__).resolve().parent.parent


def _words(spec, gap=0.1, long=0.3):
    """"hi there. | so what" -> words; "|" is a pause long enough to breathe."""
    out, t = [], 0.0
    for tok in spec.split():
        if tok == "|":
            t += 0.6
            continue
        out.append({"word": tok, "start": round(t, 3), "end": round(t + long, 3)})
        t += long + gap
    return out


PARK = ("Find somebody for me. | What's going on? | "
        "Is it a research paper or what? | "
        "Alright, so I actually came up with it. | "
        "Anything like that? | Yeah.")


def _park():
    words = _words(PARK)
    return words, sl.lines(words)


def _answer(turns, **more):
    return dict({"people": [{"id": "A", "description": "man, deep voice, right",
                             "where": "right"},
                            {"id": "B", "description": "woman in orange, left",
                             "where": "left"}],
                 "turns": [{"who": w, "from": a, "to": b} for w, a, b in turns]},
                **more)


# ---- the lines ---------------------------------------------------------------

def test_lines_are_numbered_from_one_with_no_holes():
    words, lines = _park()
    assert [ln["n"] for ln in lines] == list(range(1, len(lines) + 1))
    assert lines[0]["text"] == "Find somebody for me."
    assert lines[-1]["text"] == "Yeah."
    # Every word is in exactly one line.
    assert sorted(i for ln in lines for i in ln["idx"]) == list(range(len(words)))


def test_a_long_run_is_cut_at_its_longest_pause():
    words = _words("one two three four five six seven eight nine ten eleven twelve")
    # No punctuation and no breath: one phrase of twelve. Open a small gap.
    for w in words[7:]:
        w["start"] += 0.2
        w["end"] += 0.2
    lines = sl.lines(words)
    assert all(len(ln["idx"]) <= sl.MAX_LINE_WORDS for ln in lines)
    assert lines[0]["text"].endswith("seven") and lines[1]["text"].startswith("eight")


def test_a_run_with_no_pause_at_all_is_still_cut_short():
    words = _words(" ".join(f"w{i}" for i in range(30)))
    assert max(len(ln["idx"]) for ln in sl.lines(words)) <= sl.MAX_LINE_WORDS


# ---- the question -------------------------------------------------------------

def test_the_question_lists_every_line_with_its_time():
    _, lines = _park()
    q = sl.prompt(lines, picture=True)
    for ln in lines:
        assert f"\n{ln['n']} [" in q and ln["text"] in q
    assert "sound and picture" in q
    assert f"from 1 to {len(lines)}" in q


def test_sound_only_does_not_ask_it_to_look():
    _, lines = _park()
    q = sl.prompt(lines, picture=False, on_screen="Two people in a park.")
    assert "sound only" in q and "mouth is moving" not in q
    assert "Two people in a park." in q


def test_times_are_in_the_recording_that_is_sent_not_the_whole_video():
    words = _words("hello there. | how are you?")
    for w in words:
        w["start"] += 600
        w["end"] += 600
    lines = sl.lines(words)
    q = sl.prompt(lines, picture=False, offset=599.0)
    assert "1 [0:01.0] hello there." in q


def test_a_count_you_set_is_passed_on():
    _, lines = _park()
    assert "exactly 2 people talk" in sl.prompt(lines, picture=False, exact=2)
    assert "no more than 3 people" in sl.prompt(lines, picture=False, most=3)


def test_a_later_part_is_told_who_is_who_already():
    _, lines = _park()
    q = sl.prompt(lines[2:], picture=False,
                  known={"people": [{"id": "A", "description": "man, deep voice"}],
                         "who": {2: "B", 3: "A", 4: "B"}})
    assert "ALREADY DECIDED" in q and "A: man, deep voice" in q
    assert "3 A, 4 B" in q and "2 B" not in q        # line 2 is not in this part


# ---- the answer ---------------------------------------------------------------

def test_a_plain_answer_is_read():
    _, lines = _park()
    got = sl.read(_answer([("A", 1, 3), ("B", 4, 4), ("A", 5, 5), ("B", 6, 6)]), lines)
    assert [got["who"][n] for n in range(1, 7)] == ["A", "A", "A", "B", "A", "B"]
    assert [p["id"] for p in got["people"]] == ["A", "B"]
    assert got["people"][1]["where"] == "left"
    assert got["unsure"] == [] and got["split"] == {}


def test_numbers_as_text_and_small_letters_are_understood():
    _, lines = _park()
    got = sl.read({"people": [{"id": "a"}, {"id": "b"}],
                   "turns": [{"who": "a", "from": "1", "to": "5"},
                             {"who": "person b", "line": 6}]}, lines)
    assert got["who"][5] == "A" and got["who"][6] == "B"


def test_a_lyric_is_nobody():
    _, lines = _park()
    got = sl.read(_answer([("A", 1, 5), ("B", 6, 6)], not_speech=[2]), lines)
    assert got["who"][2] is None


def test_a_line_left_out_takes_the_one_before_and_is_marked():
    words = _words(" | ".join(f"line {i}." for i in range(1, 13)))
    lines = sl.lines(words)
    got = sl.read(_answer([("A", 1, 6), ("B", 8, 12)]), lines)
    assert got["who"][7] == "A" and got["unsure"] == [7]


def test_an_answer_that_skips_too_much_is_refused():
    _, lines = _park()
    with pytest.raises(ValueError, match="covered 3 of 6"):
        sl.read(_answer([("A", 1, 3)]), lines)


def test_an_answer_about_other_lines_is_refused():
    _, lines = _park()
    with pytest.raises(ValueError):
        sl.read(_answer([("A", 40, 60)]), lines)


def test_nobody_talking_is_refused():
    _, lines = _park()
    with pytest.raises(ValueError, match="nobody"):
        sl.read({"people": [], "turns": [], "not_speech": [1, 2, 3, 4, 5, 6]}, lines)


@pytest.mark.parametrize("junk", [None, [], "A said it all", 7])
def test_a_reply_that_is_not_an_answer_is_refused(junk):
    _, lines = _park()
    with pytest.raises(ValueError):
        sl.read(junk, lines)


def test_people_are_only_those_who_were_given_a_line():
    _, lines = _park()
    ans = _answer([("A", 1, 6)])
    assert [p["id"] for p in sl.read(ans, lines)["people"]] == ["A"]


# ---- the word that was being swallowed -----------------------------------------

def test_a_change_inside_a_line_is_cut_at_the_word_named():
    # He finishes "...the remaining two" and she starts "really" with no
    # pause and no full stop: one line, two people.
    words = _words("so that's the remaining two really you did")
    lines = sl.lines(words)
    assert len(lines) == 1
    got = sl.read(_answer([("A", 1, 1)],
                          mixed=[{"line": 1, "second": "B", "starts_at": "Really,"}]),
                  lines)
    labels, checks, names = sl.per_word(words, lines, got)
    assert names == {"A": "SPEAKER_00", "B": "SPEAKER_01"}
    assert labels == ["SPEAKER_00"] * 5 + ["SPEAKER_01"] * 3
    assert not any(checks)


def test_a_change_at_a_word_that_cannot_be_found_is_marked_not_guessed():
    words = _words("so that's the remaining two really you did")
    lines = sl.lines(words)
    got = sl.read(_answer([("A", 1, 1)],
                          mixed=[{"line": 1, "second": "B", "starts_at": "honestly"}]),
                  lines)
    labels, checks, _ = sl.per_word(words, lines, got)
    assert set(labels) == {"SPEAKER_00"} and all(checks)


def test_the_first_to_speak_is_speaker_zero_whatever_letter_they_got():
    _, lines = _park()
    words = _words(PARK)
    got = sl.read(_answer([("B", 1, 3), ("A", 4, 6)]), lines)
    labels, _, names = sl.per_word(words, lines, got)
    assert labels[0] == "SPEAKER_00" and names["B"] == "SPEAKER_00"


# ---- segments, and back onto the words ------------------------------------------

def _labelled(turns, **more):
    words, lines = _park()
    got = sl.read(_answer(turns, **more), lines)
    labels, checks, _ = sl.per_word(words, lines, got)
    return words, lines, labels, checks


def test_segments_give_back_exactly_the_labels_they_were_made_from():
    words, _, labels, checks = _labelled(
        [("A", 1, 3), ("B", 4, 4), ("A", 5, 5), ("B", 6, 6)])
    segs = sl.segments(words, labels, checks)
    assert sl.made_these(segs)
    assert [s["speaker"] for s in segs] == \
        ["SPEAKER_00", "SPEAKER_01", "SPEAKER_00", "SPEAKER_01"]
    assert [w.get("speaker") for w in sl.stamp(words, segs)] == labels


def test_words_whose_times_overlap_still_come_back_right():
    words, _, labels, checks = _labelled([("A", 1, 3), ("B", 4, 6)])
    last_a = max(i for i, x in enumerate(labels) if x == "SPEAKER_00")
    words[last_a]["end"] = words[last_a + 1]["start"] + 0.2      # runs into B
    segs = sl.segments(words, labels, checks)
    assert all(a["end"] <= b["start"] for a, b in zip(segs, segs[1:]))
    assert [w.get("speaker") for w in sl.stamp(words, segs)] == labels


def test_a_lyric_between_two_turns_of_one_person_stays_nobodys():
    words, lines, labels, checks = _labelled([("A", 1, 6)], not_speech=[2])
    segs = sl.segments(words, labels, checks)
    assert len(segs) == 2
    stamped = sl.stamp([dict(w, speaker="SPEAKER_07") for w in words], segs)
    lyric = [stamped[i] for i in lines[1]["idx"]]
    assert all("speaker" not in w for w in lyric)     # an old label is cleared too


def test_a_doubtful_line_is_its_own_segment_and_marks_its_words():
    words, lines, labels, checks = _labelled([("A", 1, 6)], unsure=[4])
    segs = sl.segments(words, labels, checks)
    assert [bool(s.get("check")) for s in segs] == [False, True, False]
    stamped = sl.stamp(words, segs)
    assert [bool(w.get("spk_check")) for w in stamped] == \
        [i in lines[3]["idx"] for i in range(len(words))]


def test_segments_from_the_voice_analyser_are_not_mistaken_for_these():
    assert not sl.made_these([{"start": 0, "end": 1, "speaker": "SPEAKER_00"}])
    assert not sl.made_these([])
    assert not sl.made_these([{"start": 0, "end": 1, "speaker": "S", "src": "listen"},
                              {"start": 1, "end": 2, "speaker": "S"}])


# ---- the second opinion ----------------------------------------------------------

def _voice(words, lines, per_line):
    out = [dict(w) for w in words]
    for ln, lab in zip(lines, per_line):
        for i in ln["idx"]:
            if lab:
                out[i]["speaker"] = lab
    return out


def test_two_witnesses_that_agree_use_different_names_for_the_same_people():
    words, lines, labels, _ = _labelled(
        [("A", 1, 3), ("B", 4, 4), ("A", 5, 5), ("B", 6, 6)])
    voice = _voice(words, lines, ["V9", "V9", "V9", "V2", "V9", "V2"])
    got = sl.compare(words, lines, labels, voice)
    assert (got["agree"], got["differ"]) == (6, 0)
    assert got["voice_is"] == {"V9": "SPEAKER_00", "V2": "SPEAKER_01"}


def test_a_line_they_give_to_different_people_is_a_disagreement():
    words, lines, labels, _ = _labelled(
        [("A", 1, 3), ("B", 4, 4), ("A", 5, 5), ("B", 6, 6)])
    voice = _voice(words, lines, ["V0", "V0", "V0", "V1", "V1", "V1"])
    got = sl.compare(words, lines, labels, voice)
    assert got["lines"] == [5] and got["differ"] == 1 and got["agree"] == 5


def test_an_analyser_that_heard_one_voice_disagrees_about_no_line():
    words, lines, labels, _ = _labelled(
        [("A", 1, 3), ("B", 4, 4), ("A", 5, 5), ("B", 6, 6)])
    voice = _voice(words, lines, ["V0"] * 6)
    got = sl.compare(words, lines, labels, voice)
    assert got["differ"] == 0 and got["lines"] == []
    assert got["voice_people"] == 1


def test_a_stray_voice_over_music_is_not_a_disagreement():
    # The park clip: the analyser calls line 2 "MUSIC", a voice of its own.
    words, lines, labels, _ = _labelled(
        [("A", 1, 3), ("B", 4, 4), ("A", 5, 5), ("B", 6, 6)])
    voice = _voice(words, lines, ["V0", "MUSIC", "V0", "V1", "V0", "V1"])
    got = sl.compare(words, lines, labels, voice)
    assert got["differ"] == 0 and got["agree"] == 6
    assert got["voice_people"] == 3


def test_a_line_the_analyser_did_not_label_has_no_second_opinion():
    words, lines, labels, _ = _labelled([("A", 1, 3), ("B", 4, 6)])
    voice = _voice(words, lines, ["V0", None, "V0", "V1", "V1", "V1"])
    got = sl.compare(words, lines, labels, voice)
    assert (got["agree"], got["differ"], got["silent"]) == (5, 0, 1)


# ---- long recordings ---------------------------------------------------------------

def _long(minutes):
    words = []
    t = 0.0
    k = 0
    while t < minutes * 60:
        for tok in ("here", "is", "line", f"{k}."):
            words.append({"word": tok, "start": round(t, 2), "end": round(t + 0.4, 2)})
            t += 0.5
        t += 1.0
        k += 1
    return words


def test_a_short_recording_is_one_part():
    lines = sl.lines(_long(5))
    parts = sl.parts(lines)
    assert len(parts) == 1 and parts[0]["lines"] == lines


def test_a_long_recording_is_cut_into_parts_that_repeat_a_little():
    lines = sl.lines(_long(20))
    parts = sl.parts(lines)
    assert len(parts) >= 3
    assert {ln["n"] for p in parts for ln in p["lines"]} == {ln["n"] for ln in lines}
    for a, b in zip(parts, parts[1:]):
        assert b["repeated"] >= 1
        assert b["lines"][0]["n"] == a["lines"][-1]["n"] - b["repeated"] + 1
        assert a["end"] - b["start"] <= sl.PART_REPEAT_SECONDS + 5
    assert all(p["end"] - p["start"] <= sl.PART_SECONDS * 1.3 for p in parts)


def test_cutting_always_finishes():
    # One line longer than the whole repeat must not stall the cutter.
    lines = [{"n": i + 1, "idx": [i], "start": i * 100.0, "end": i * 100.0 + 99,
              "text": "x"} for i in range(12)]
    parts = sl.parts(lines)
    assert {ln["n"] for p in parts for ln in p["lines"]} == set(range(1, 13))


def _part_reading(part, who_by_n, people=("A", "B")):
    return {"people": [{"id": x, "description": f"person {x}", "where": "unknown"}
                       for x in people],
            "who": {ln["n"]: who_by_n(ln["n"]) for ln in part["lines"]},
            "unsure": [], "split": {}}


def test_parts_that_kept_their_letters_join_as_they_are():
    lines = sl.lines(_long(20))
    parts = sl.parts(lines)
    truth = lambda n: "A" if (n // 5) % 2 == 0 else "B"         # noqa: E731
    got = sl.join([_part_reading(p, truth) for p in parts], parts)
    assert all(got["who"][ln["n"]] == truth(ln["n"]) for ln in lines)
    assert [p["id"] for p in got["people"]] == ["A", "B"]


def test_a_part_that_swapped_the_letters_is_put_back():
    lines = sl.lines(_long(20))
    parts = sl.parts(lines)
    truth = lambda n: "A" if (n // 5) % 2 == 0 else "B"         # noqa: E731
    flip = lambda n: "B" if truth(n) == "A" else "A"            # noqa: E731
    readings = [_part_reading(parts[0], truth), _part_reading(parts[1], flip)] + \
               [_part_reading(p, truth) for p in parts[2:]]
    got = sl.join(readings, parts)
    assert all(got["who"][ln["n"]] == truth(ln["n"]) for ln in lines)


def test_a_swap_is_seen_even_when_only_one_of_them_speaks_in_the_repeat():
    lines = sl.lines(_long(20))
    parts = sl.parts(lines)
    edge = parts[1]["lines"][parts[1]["repeated"] - 1]["n"]
    truth = lambda n: "A" if n <= edge + 3 else "B"             # noqa: E731
    flip = lambda n: "B" if truth(n) == "A" else "A"            # noqa: E731
    got = sl.join([_part_reading(parts[0], truth), _part_reading(parts[1], flip)],
                  parts[:2])
    assert all(got["who"][ln["n"]] == truth(ln["n"]) for ln in parts[1]["lines"])


def test_someone_new_in_a_later_part_is_a_new_person():
    lines = sl.lines(_long(20))
    parts = sl.parts(lines)
    last = parts[1]["lines"][-1]["n"]
    two = lambda n: "A" if n % 2 else "B"                      # noqa: E731
    three = lambda n: "C" if n == last else two(n)             # noqa: E731
    got = sl.join([_part_reading(parts[0], two),
                   _part_reading(parts[1], three, people=("A", "B", "C"))], parts[:2])
    assert got["who"][last] == "C"
    assert [p["id"] for p in got["people"]] == ["A", "B", "C"]


def test_a_missing_part_is_not_papered_over():
    lines = sl.lines(_long(20))
    parts = sl.parts(lines)
    with pytest.raises(ValueError):
        sl.join([_part_reading(parts[0], lambda n: "A")], parts)


# ---- in the app: stamping ------------------------------------------------------------

def test_the_listeners_turns_reach_the_words_untouched(app_mod):
    # Two words from the other person inside a phrase. From the voice
    # analyser that is a slip and is smoothed away; from the listener it is
    # what was heard, and stays.
    words = _words("so that's the remaining two really you did")
    lines = sl.lines(words)
    got = sl.read(_answer([("A", 1, 1)],
                          mixed=[{"line": 1, "second": "B", "starts_at": "you"}]), lines)
    labels, checks, _ = sl.per_word(words, lines, got)
    heard = sl.segments(words, labels, checks)
    assert [w.get("speaker") for w in app_mod._words_stamped_from(words, heard)] == labels

    same_turns_from_the_analyser = [{k: v for k, v in s.items() if k != "src"}
                                    for s in heard]
    smoothed = app_mod._words_stamped_from(words, same_turns_from_the_analyser)
    assert {w.get("speaker") for w in smoothed} == {"SPEAKER_00"}


def test_a_hand_correction_settles_a_doubtful_word(app_mod):
    words = [{"word": "yeah", "start": 1.0, "end": 1.2, "speaker": "SPEAKER_00",
              "spk_check": True}]
    app_mod._apply_speaker_fixes(words, {"1.000": "SPEAKER_00"})
    assert "spk_check" not in words[0]


# ---- in the app: asking ---------------------------------------------------------------

@pytest.fixture
def heard_job(app_mod, tmp_path, monkeypatch):
    """A job with the park transcript, a stand-in file to send, and a model
    whose replies the test scripts."""
    monkeypatch.setattr(app_mod, "UPLOAD_DIR", tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    asked = []

    def fake_media(video_path, stem, *, start=0.0, length=None, picture=False):
        out = tmp_path / f"{stem}.listen.bin"
        out.write_bytes(b"sound")
        asked.append({"start": start, "length": length, "picture": picture})
        return (out, "video/mp4", "sound and picture") if picture \
            else (out, "audio/mp3", "sound")

    monkeypatch.setattr(app_mod, "_listen_media", fake_media)
    replies = []
    prompts = []

    def fake_call(prompt, media, mime):
        prompts.append((prompt, mime))
        r = replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r(prompt) if callable(r) else r

    monkeypatch.setattr(app_mod, "_gemini_listen_call", fake_call)
    return {"id": "park", "video": tmp_path / "park.mp4", "replies": replies,
            "prompts": prompts, "media": asked}


PARK_TURNS = [("A", 1, 3), ("B", 4, 4), ("A", 5, 5), ("B", 6, 6)]


def test_a_short_clip_is_sent_with_its_picture_and_comes_back_labelled(app_mod, heard_job):
    words = _words(PARK)
    heard_job["replies"].append(_answer(PARK_TURNS))
    got = app_mod._listen_to_speakers("park", heard_job["video"], words)
    assert heard_job["media"] == [{"start": 0.0, "length": None, "picture": True}]
    assert heard_job["prompts"][0][1] == "video/mp4"
    assert "sound and picture" in heard_job["prompts"][0][0]
    assert len(got["labels"]) == len(words)
    assert [p["id"] for p in got["people"]] == ["SPEAKER_00", "SPEAKER_01"]
    assert got["people"][1]["description"] == "woman in orange, left"
    assert got["sent"] == "sound and picture" and got["parts"] == 1
    assert got["cached"] is False


def test_the_answer_is_kept_so_asking_again_costs_nothing(app_mod, heard_job):
    words = _words(PARK)
    heard_job["replies"].append(_answer(PARK_TURNS))
    first = app_mod._listen_to_speakers("park", heard_job["video"], words)
    again = app_mod._listen_to_speakers("park", heard_job["video"], words)
    assert len(heard_job["prompts"]) == 1                 # the model was asked once
    assert again["cached"] is True and again["labels"] == first["labels"]


def test_changed_words_are_listened_to_again(app_mod, heard_job):
    words = _words(PARK)
    heard_job["replies"] += [_answer(PARK_TURNS), _answer(PARK_TURNS)]
    app_mod._listen_to_speakers("park", heard_job["video"], words)
    words[0]["word"] = "Fund"
    app_mod._listen_to_speakers("park", heard_job["video"], words)
    assert len(heard_job["prompts"]) == 2


def test_a_longer_clip_goes_as_sound_with_the_notes_from_the_stills(
        app_mod, heard_job, monkeypatch):
    words = _long(5)
    lines = sl.lines(words)
    monkeypatch.setattr(app_mod, "_job_clip_brief", lambda j: {"stub": True})
    monkeypatch.setattr(app_mod.clip_brief, "as_prompt_text",
                        lambda brief, **kw: "Two people at a desk.")
    heard_job["replies"].append(_answer([("A", 1, len(lines))]))
    got = app_mod._listen_to_speakers("park", heard_job["video"], words)
    assert heard_job["media"][0]["picture"] is False
    assert "Two people at a desk." in heard_job["prompts"][0][0]
    assert got["sent"] == "sound"


def test_a_long_recording_is_asked_in_parts_and_each_is_told_the_last(app_mod, heard_job):
    words = _long(20)
    lines = sl.lines(words)
    parts = sl.parts(lines)
    truth = lambda n: "A" if (n // 5) % 2 == 0 else "B"         # noqa: E731

    def reply(part):
        return {"people": [{"id": "A", "description": "host"},
                           {"id": "B", "description": "guest"}],
                "turns": [{"who": truth(ln["n"]), "from": ln["n"], "to": ln["n"]}
                          for ln in part["lines"]]}

    heard_job["replies"] += [reply(p) for p in parts]
    got = app_mod._listen_to_speakers("park", heard_job["video"], words)
    assert got["parts"] == len(parts) == len(heard_job["prompts"])
    assert "ALREADY DECIDED" not in heard_job["prompts"][0][0]
    assert "ALREADY DECIDED" in heard_job["prompts"][1][0]
    assert "A: host" in heard_job["prompts"][1][0]
    # Each part is cut out of the recording, not sent whole.
    assert all(m["length"] and m["length"] < 500 for m in heard_job["media"])
    assert heard_job["media"][1]["start"] > 200
    want = {"A": "SPEAKER_00", "B": "SPEAKER_01"}
    for ln in lines:
        assert {got["labels"][i] for i in ln["idx"]} == {want[truth(ln["n"])]}


def test_if_one_part_fails_the_whole_answer_is_dropped(app_mod, heard_job):
    words = _long(20)
    parts = sl.parts(sl.lines(words))
    heard_job["replies"] += [
        {"people": [{"id": "A"}],
         "turns": [{"who": "A", "from": parts[0]["lines"][0]["n"],
                    "to": parts[0]["lines"][-1]["n"]}]},
        RuntimeError("the model refused the recording (503)")]
    with pytest.raises(RuntimeError, match="503"):
        app_mod._listen_to_speakers("park", heard_job["video"], words)
    assert not (app_mod.UPLOAD_DIR / "park_listen.json").exists()


def test_a_recording_past_the_limit_is_not_sent(app_mod, heard_job, monkeypatch):
    monkeypatch.setattr(app_mod, "SPEAKER_LISTEN_MAX_SECONDS", 60.0)
    with pytest.raises(ValueError, match="limit for listening"):
        app_mod._listen_to_speakers("park", heard_job["video"], _long(5))
    assert heard_job["prompts"] == []


def test_a_count_you_set_is_kept_to(app_mod, heard_job):
    words = _words(PARK)
    heard_job["replies"].append(_answer(PARK_TURNS))
    with pytest.raises(ValueError, match="Speakers is set to 3"):
        app_mod._listen_to_speakers("park", heard_job["video"], words, exact=3)
    assert "exactly 3 people talk" in heard_job["prompts"][0][0]


def test_the_file_that_was_sent_is_not_left_behind(app_mod, heard_job):
    heard_job["replies"].append(_answer(PARK_TURNS))
    app_mod._listen_to_speakers("park", heard_job["video"], _words(PARK))
    assert list(app_mod.UPLOAD_DIR.glob("*.listen.*")) == []


def test_without_a_google_key_it_says_so(app_mod, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    ok, why = app_mod._speaker_listen_ready()
    assert not ok and "GEMINI_API_KEY" in why
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    assert app_mod._speaker_listen_ready() == (True, "")
    monkeypatch.setattr(app_mod, "SPEAKER_LISTEN", False)
    assert app_mod._speaker_listen_ready()[0] is False


def test_a_network_failure_never_repeats_the_key(app_mod, monkeypatch):
    requests = pytest.importorskip("requests")
    monkeypatch.setenv("GEMINI_API_KEY", "SECRET-KEY-123")
    monkeypatch.setattr(app_mod.time, "sleep", lambda s: None)

    def boom(url, **kw):
        raise requests.ConnectionError(f"Max retries exceeded with url: {url}")

    monkeypatch.setattr(requests, "post", boom)
    with pytest.raises(RuntimeError) as err:
        app_mod._gemini_listen_call("who?", b"sound", "audio/mp3")
    assert "SECRET-KEY-123" not in str(err.value)
    assert "ConnectionError" in str(err.value)


def test_the_recording_goes_in_the_request_and_a_busy_model_is_tried_again(
        app_mod, monkeypatch):
    requests = pytest.importorskip("requests")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(app_mod.time, "sleep", lambda s: None)
    sent = []

    class Reply:
        def __init__(self, code, body):
            self.status_code, self._body, self.text = code, body, json.dumps(body)

        def json(self):
            return self._body

    def post(url, json=None, timeout=None):
        sent.append(json)
        if len(sent) == 1:
            return Reply(503, {"error": "busy"})
        return Reply(200, {"candidates": [{"content": {"parts": [
            {"text": "thinking about it", "thought": True},
            {"text": '{"people": [{"id": "A"}], "turns": []}'}]}}]})

    monkeypatch.setattr(requests, "post", post)
    got = app_mod._gemini_listen_call("who?", b"sound", "audio/mp3")
    assert got == {"people": [{"id": "A"}], "turns": []}
    assert len(sent) == 2
    media, question = sent[0]["contents"][0]["parts"]
    assert media["inline_data"]["mime_type"] == "audio/mp3"
    assert question == {"text": "who?"}
    assert sent[0]["generationConfig"]["temperature"] == 0


def test_the_copy_to_send_is_small_and_real(app_mod, clip, tmp_path, monkeypatch):
    if not shutil.which("ffprobe"):
        pytest.skip("ffprobe not on PATH")
    monkeypatch.setattr(app_mod, "UPLOAD_DIR", tmp_path)

    def streams(path):
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries",
             "stream=codec_type,width,height,sample_rate,channels",
             "-of", "json", str(path)], capture_output=True, text=True, check=True)
        return {s["codec_type"]: s for s in json.loads(out.stdout)["streams"]}

    path, mime, sent = app_mod._listen_media(clip, "probe", picture=True)
    got = streams(path)
    assert (mime, sent) == ("video/mp4", "sound and picture")
    assert (got["video"]["width"], got["video"]["height"]) == (360, 640)
    assert got["audio"]["sample_rate"] == "16000" and got["audio"]["channels"] == 1
    assert path.stat().st_size < 400_000

    path, mime, sent = app_mod._listen_media(clip, "probe", start=0.5, length=1.0)
    got = streams(path)
    assert sent == "sound" and mime.startswith("audio/") and "video" not in got


# ---- in the app: the whole analysis ----------------------------------------------------

def _install_voice(app_mod, monkeypatch, by_level):
    calls = []
    monkeypatch.setattr(app_mod, "_probe_analyze_deps",
                        lambda: {"diarization_ok": True, "faces_ok": False,
                                 "error": None, "faces_error": "no mediapipe here"})
    monkeypatch.setattr(app_mod, "_get_diarization_pipeline", lambda: object())
    monkeypatch.setattr(app_mod, "_diarization_torch_threads", lambda: 1)
    monkeypatch.setattr(app_mod, "_load_wav_waveform", lambda p: (None, 16000))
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


def _heard(words, turns, **more):
    lines = sl.lines(words)
    reading = sl.read(_answer(turns, **more), lines)
    labels, checks, names = sl.per_word(words, lines, reading)
    return {"labels": labels, "checks": checks,
            "people": [{"id": names[p["id"]], "description": p["description"],
                        "where": p["where"]} for p in reading["people"]],
            "lines": len(lines), "unsure": len(reading["unsure"]),
            "sent": "sound and picture", "parts": 1, "model": "m", "seconds": 1.0}


def _voice_segments(words, lines, per_line):
    return [{"start": words[ln["idx"][0]]["start"], "end": words[ln["idx"][-1]]["end"],
             "speaker": lab} for ln, lab in zip(lines, per_line) if lab]


def test_the_park_clip_listened_to_is_two_people(app_mod, tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod, "UPLOAD_DIR", tmp_path)
    words = _words(PARK)
    lines = sl.lines(words)
    # What the voice analyser made of it over the music: four voices.
    muddle = _voice_segments(words, lines,
                             ["SPEAKER_00", "SPEAKER_02", "SPEAKER_00",
                              "SPEAKER_01", "SPEAKER_03", "SPEAKER_01"])
    calls = _install_voice(app_mod, monkeypatch,
                           {"normal": muddle, "split": muddle, "split_more": muddle})
    got = app_mod.analyze_reframe(
        tmp_path / "park.mp4", words=words,
        listen=lambda: _heard(words, PARK_TURNS))

    assert got["stats"]["speaker_count"] == 2
    assert app_mod.speaker_listen.made_these(got["diarization"])
    assert got["diarization_voice"]                          # kept for comparison
    # One pass, as the second opinion, for no more voices than were heard.
    assert [c[0] for c in calls] == ["normal"]
    assert calls[0][1].get("max_speakers") == 2
    note = got["stats"]["speaker_detection"]["listen"]
    assert note["used"] is True and len(note["people"]) == 2
    assert note["sent"] == "sound and picture"
    stamped = app_mod._words_stamped_from(words, got["diarization"])
    assert [w.get("speaker") for w in stamped] == _heard(words, PARK_TURNS)["labels"]


def test_a_line_the_two_disagree_on_is_marked(app_mod, tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod, "UPLOAD_DIR", tmp_path)
    words = _words(PARK)
    lines = sl.lines(words)
    voice = _voice_segments(words, lines, ["SPEAKER_00", "SPEAKER_00", "SPEAKER_00",
                                           "SPEAKER_01", "SPEAKER_01", "SPEAKER_01"])
    _install_voice(app_mod, monkeypatch, {"normal": voice})
    got = app_mod.analyze_reframe(tmp_path / "park.mp4", words=words,
                                  listen=lambda: _heard(words, PARK_TURNS))
    note = got["stats"]["speaker_detection"]["listen"]
    assert (note["agree"], note["differ"], note["to_check"]) == (5, 1, 1)
    stamped = app_mod._words_stamped_from(words, got["diarization"])
    marked = {i for i, w in enumerate(stamped) if w.get("spk_check")}
    assert marked == set(lines[4]["idx"])                    # "Anything like that?"
    # The listener's answer is the one on the words.
    assert stamped[lines[4]["idx"][0]]["speaker"] == "SPEAKER_00"


def test_if_listening_fails_the_voice_analyser_stands_as_before(
        app_mod, tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod, "UPLOAD_DIR", tmp_path)
    words = _words(PARK)
    lines = sl.lines(words)
    voice = _voice_segments(words, lines, ["SPEAKER_00", "SPEAKER_00", "SPEAKER_00",
                                           "SPEAKER_01", "SPEAKER_00", "SPEAKER_01"])
    calls = _install_voice(app_mod, monkeypatch,
                           {"normal": voice, "split": voice, "split_more": voice})

    def broken():
        raise RuntimeError("the model refused the recording (503): busy")

    got = app_mod.analyze_reframe(tmp_path / "park.mp4", words=words, listen=broken)
    assert not app_mod.speaker_listen.made_these(got["diarization"])
    assert "diarization_voice" not in got
    assert got["stats"]["speaker_count"] == 2
    assert [c[0] for c in calls] == ["normal", "split"]      # the ladder, as before
    note = got["stats"]["speaker_detection"]["listen"]
    assert note["used"] is False and "503" in note["why"]


def test_without_a_listener_nothing_changes(app_mod, tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod, "UPLOAD_DIR", tmp_path)
    words = _words(PARK)
    lines = sl.lines(words)
    voice = _voice_segments(words, lines, ["SPEAKER_00"] * 3 + ["SPEAKER_01"] * 3)
    _install_voice(app_mod, monkeypatch,
                   {"normal": voice, "split": voice, "split_more": voice})
    got = app_mod.analyze_reframe(tmp_path / "park.mp4", words=words)
    assert "listen" not in got["stats"]["speaker_detection"]
    assert "diarization_voice" not in got


def test_two_at_once_is_still_reported_under_the_new_names(app_mod, tmp_path,
                                                         monkeypatch):
    monkeypatch.setattr(app_mod, "UPLOAD_DIR", tmp_path)
    words = _words(PARK)
    lines = sl.lines(words)
    # The analyser numbered them the other way round, and heard them talk
    # over each other for a moment.
    voice = _voice_segments(words, lines, ["SPEAKER_01"] * 3 + ["SPEAKER_00"] * 3)
    voice[2]["end"] = voice[3]["start"] + 0.5
    _install_voice(app_mod, monkeypatch, {"normal": voice})
    got = app_mod.analyze_reframe(tmp_path / "park.mp4", words=words,
                                  listen=lambda: _heard(words, [("A", 1, 3), ("B", 4, 6)]))
    assert len(got["overlaps"]) == 1
    assert got["overlaps"][0]["speakers"] == ["SPEAKER_00", "SPEAKER_01"]
    assert got["stats"]["speaker_detection"]["listen"]["differ"] == 0


# ---- what the page says ----------------------------------------------------------------

def _say(det):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not on PATH")
    js = (BURNER / "static" / "app.js").read_text(encoding="utf-8")
    fn = js[js.index("function describeSpeakerListening("):
            js.index("window.describeSpeakerDetection")]
    fn = fn.replace("window.describeSpeakerListening = describeSpeakerListening;", "")
    body = fn + f";console.log(JSON.stringify(describeSpeakerDetection({json.dumps(det)})));"
    res = subprocess.run([node, "-e", body], capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def test_the_page_says_what_was_heard_and_what_to_check():
    said = _say({"mode": "auto", "passes": [{"speaker_count": 4}],
                 "listen": {"used": True, "sent": "sound and picture",
                            "people": [{"description": "man in a black hoodie, right"},
                                       {"description": "woman in orange, left"}],
                            "agree": 5, "differ": 1, "to_check": 1, "voice_people": 2}})
    assert "listened to the clip (sound and picture)" in said
    assert "heard 2 people talking: man in a black hoodie, right; woman in orange, left" in said
    assert "agreed on 5 of 6 lines" in said and "1 line marked" in said


def test_the_page_says_when_the_analyser_could_not_tell_them_apart():
    said = _say({"mode": "auto", "passes": [{"speaker_count": 1}],
                 "listen": {"used": True, "sent": "sound", "people": [{}, {}],
                            "agree": 0, "differ": 0, "to_check": 0, "voice_people": 4}})
    assert "heard 2 people talking" in said
    assert "voice analyser heard 4 voices" in said


def test_the_page_says_why_it_did_not_listen():
    said = _say({"mode": "auto",
                 "passes": [{"sensitivity": "normal", "speaker_count": 2},
                            {"sensitivity": "split", "speaker_count": 2}],
                 "listen": {"used": False, "why": "no Google key is set (GEMINI_API_KEY)"}})
    assert "held steady across 2 passes" in said
    assert "could not listen to the clip (no Google key is set (GEMINI_API_KEY))" in said


def test_a_video_never_listened_to_reads_as_it_always_did():
    said = _say({"mode": "auto",
                 "passes": [{"sensitivity": "normal", "speaker_count": 2},
                            {"sensitivity": "split", "speaker_count": 2}]})
    assert said == " — held steady across 2 passes"
