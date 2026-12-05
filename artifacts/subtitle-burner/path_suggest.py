"""What is this video, and what should be made from it?

The app used to ask "what are you making?" before it had seen anything. A
person had to know that two people answering questions is the Shorts card
if it is long and the To-camera card if it is short, and to know it before
upload. This is the other order: look first, then recommend, and leave
every other door open.

It reads two things that already exist and decides nothing new about the
footage itself:

  - the clip brief (clip_brief.py): what a model saw in a few frames --
    the format it looks like and the people on screen;
  - the transcript: how long, how much talking, how many questions, and how
    many voices if the speakers have been analysed.

Everything here is fixed rules over those facts, so the same video always
gets the same answer and every recommendation can say why. No model is
called, and nothing is asked that the brief did not already ask.

No Flask, no HTTP, no files: facts in, a verdict and a ranked list out.
"""
from __future__ import annotations

VERSION = 1

# What a single video can be, in words a person would use.
KINDS = {
    "interview": "Interview",
    "conversation": "Conversation",
    "talking_head": "One person to camera",
    "screen": "Screen recording or tutorial",
    "voiceover": "Voiceover over footage",
    "footage": "Footage with little talking",
    "unknown": "A video",
}

# Every door, so "something else" is always the complete list.
TEMPLATES = ("tocamera", "shorts", "recap", "interviews", "compilation", "session")

# Talking that fills less than this share of the clip is not what the clip
# is for; neither is a handful of words.
MIN_TALK_SHARE = 0.25
MIN_TALK_WORDS = 25
# A voice needs this share of the words to count as a person. The same
# floor the speaker analysis uses, for the same reason.
MIN_VOICE_SHARE = 0.04
# "Long" is where one video comfortably holds several clips.
LONG_TALK_S = 240.0

_MULTI_PERSON_FORMATS = ("interview", "podcast", "panel")
_SCREEN_FORMATS = ("screen_recording", "tutorial", "product_demo")


def _num(v, default=0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def transcript_facts(words: list | None, duration: float) -> dict:
    """What the words alone say about a clip."""
    spans, questions, by_voice = [], 0, {}
    for w in words or []:
        if not isinstance(w, dict):
            continue
        text = str(w.get("word") or w.get("text") or "").strip()
        if not text:
            continue
        a, b = _num(w.get("start")), _num(w.get("end"))
        spans.append((a, max(a, b)))
        if text.endswith("?"):
            questions += 1
        voice = w.get("speaker")
        if voice:
            by_voice[voice] = by_voice.get(voice, 0) + 1

    n = len(spans)
    # Time someone is actually talking: words joined across gaps shorter
    # than a breath, so a pause between sentences is not counted as speech
    # and a long silence is not counted at all.
    talking, run_a, run_b = 0.0, None, None
    for a, b in sorted(spans):
        if run_a is None:
            run_a, run_b = a, b
        elif a - run_b <= 1.0:
            run_b = max(run_b, b)
        else:
            talking += run_b - run_a
            run_a, run_b = a, b
    if run_a is not None:
        talking += run_b - run_a

    duration = max(0.0, _num(duration))
    if duration <= 0 and spans:
        duration = max(b for _a, b in spans)
    labelled = sum(by_voice.values())
    voices = None
    if labelled:
        voices = sum(1 for c in by_voice.values()
                     if c / labelled >= MIN_VOICE_SHARE) or 1
    return {
        "words": n,
        "duration": round(duration, 1),
        "talking_s": round(talking, 1),
        "talk_share": round(talking / duration, 3) if duration > 0 else 0.0,
        "questions": questions,
        # None means "never analysed", which is different from one voice.
        "voices": voices,
    }


def clip_facts(*, job_id: str = "", name: str = "", duration: float = 0.0,
               words: list | None = None, brief: dict | None = None) -> dict:
    """Everything known about one clip, from both sources, in one place."""
    facts = transcript_facts(words, duration or _num((brief or {}).get("duration")))
    facts.update({"job_id": job_id, "name": name, "looked": False,
                  "format": None, "people": None, "summary": "",
                  "screen": False})
    if isinstance(brief, dict) and brief:
        facts["looked"] = True
        facts["format"] = brief.get("format") or None
        people = brief.get("people")
        if isinstance(people, list):
            # A bystander walking through shot is not who the video is of.
            facts["people"] = sum(
                1 for p in people
                if isinstance(p, dict) and p.get("role_guess") != "bystander")
        facts["summary"] = str(brief.get("summary") or "")[:400]
        sc = brief.get("screen_content")
        facts["screen"] = bool(isinstance(sc, dict) and sc.get("present"))
    return facts


def _minutes(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    if seconds < 90:
        return f"{int(round(seconds))} sec"
    m = seconds / 60.0
    return f"{m:.0f} min" if m >= 10 or abs(m - round(m)) < 0.05 else f"{m:.1f} min"


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def detect(clip: dict) -> dict:
    """One clip's facts -> what kind of video it is, and how sure.

    The order of the rules is the order of the evidence: what was SEEN to
    be a screen or a table of people outranks a guess from punctuation.
    """
    fmt = clip.get("format")
    people = clip.get("people")
    voices = clip.get("voices")
    questions = int(clip.get("questions") or 0)
    looked = bool(clip.get("looked"))
    talking = (clip.get("words", 0) >= MIN_TALK_WORDS
               and clip.get("talk_share", 0.0) >= MIN_TALK_SHARE)

    several_seen = looked and (fmt in _MULTI_PERSON_FORMATS
                               or (people is not None and people >= 2))
    several_heard = voices is not None and voices >= 2

    if looked and (fmt in _SCREEN_FORMATS or (clip.get("screen") and not people)):
        kind = "screen"
    elif not talking:
        kind = "footage"
    elif looked and fmt == "voiceover_broll" and not several_heard:
        kind = "voiceover"
    elif several_seen or several_heard:
        # Questions are what separate an interview from two people talking.
        asked = questions >= 3 or fmt == "interview"
        kind = "interview" if asked and fmt not in ("podcast", "panel") \
            else "conversation"
    elif talking:
        kind = "talking_head"
    else:
        kind = "unknown"

    # How sure: two sources agreeing is high, one is medium, and words
    # alone -- no picture, no speaker analysis -- is low and says so.
    if kind in ("interview", "conversation"):
        confidence = "high" if (several_seen and several_heard) else "medium"
    elif kind == "talking_head":
        if looked and voices is not None:
            confidence = "high"
        elif looked or voices is not None:
            confidence = "medium"
        else:
            confidence = "low"
    elif kind in ("screen", "voiceover"):
        confidence = "medium"
    elif kind == "footage":
        confidence = "medium" if looked else "low"
    else:
        confidence = "low"

    facts = []
    if people is not None:
        facts.append("nobody on screen" if people == 0
                     else _plural(people, "person", "people") + " on screen")
    if voices is not None:
        facts.append(_plural(voices, "voice") + " heard")
    if clip.get("duration"):
        facts.append(_minutes(clip["duration"]))
    if talking and questions:
        facts.append(_plural(questions, "question"))
    if not talking:
        facts.append("little or no talking")

    based_on = []
    if looked:
        based_on.append("the picture")
    if clip.get("words"):
        based_on.append("the transcript")
    if voices is not None:
        based_on.append("the speaker analysis")

    missing = []
    if not looked:
        missing.append("The picture could not be looked at, so this is from "
                       "the words alone.")
    if voices is None and kind in ("interview", "conversation", "talking_head"):
        missing.append("Speakers have not been analysed yet, so the number "
                       "of voices is not known.")

    return {"kind": kind, "label": KINDS[kind], "confidence": confidence,
            "facts": facts, "based_on": based_on, "missing": missing,
            "summary": clip.get("summary") or ""}


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _round_to(v: float, step: int) -> int:
    return int(round(v / step) * step)


def _shorts(duration: float, *, why: str, per_clip: int = 35) -> dict:
    count = int(_clamp(round(duration / 100.0), 2, 8))
    return {"template": "shorts", "title": "Several short clips", "why": why,
            "preset": {"count": count, "clip_sec": per_clip}}


def _one_piece(duration: float, *, why: str) -> dict:
    # Roughly half of it, never longer than a minute and a half: a cut-down
    # is for the feed, and the editor can always be told to keep more.
    target = int(_clamp(_round_to(duration * 0.5, 5), 20, 90))
    return {"template": "tocamera", "title": "One edited piece", "why": why,
            "preset": {"target_sec": target, "tighten": True}}


def suggest_for_clip(clip: dict, verdict: dict | None = None) -> list:
    """Ranked paths for one video. The first is the recommendation."""
    verdict = verdict or detect(clip)
    kind = verdict["kind"]
    dur = float(clip.get("duration") or 0.0)
    q = int(clip.get("questions") or 0)
    length = _minutes(dur)
    out: list = []

    if kind in ("interview", "conversation"):
        answers = (f"{length} with {_plural(q, 'question')}" if q >= 3
                   else f"{length} of conversation")
        clips = _shorts(dur, why=f"It is {answers} — each strong answer can "
                                 "stand as a clip of its own.")
        piece = _one_piece(dur, why="Cut down to the best exchange, captioned, "
                                    "with each speaker framed.")
        out = [clips, piece] if dur >= LONG_TALK_S else \
              [piece] + ([clips] if dur >= 90 else [])
    elif kind == "talking_head":
        piece = _one_piece(dur, why="One person talking: tighten it, caption "
                                    "it and keep the strongest stretch.")
        clips = _shorts(dur, why=f"At {length} there is room for several "
                                 "separate points, each as its own clip.")
        out = [clips, piece] if dur >= 300 else \
              [piece] + ([clips] if dur >= 120 else [])
    elif kind == "screen":
        piece = _one_piece(dur, why="A screen walkthrough: trim the waiting, "
                                    "caption the narration.")
        piece["preset"]["target_sec"] = int(_clamp(_round_to(dur * 0.7, 5), 20, 180))
        out = [piece]
        if dur >= 300:
            out.append(_shorts(dur, why="Each step of the walkthrough can be "
                                        "its own short tip.", per_clip=45))
    elif kind == "voiceover":
        out = [_one_piece(dur, why="A narrated piece: tighten the narration "
                                   "and caption it over the footage.")]
    elif kind == "footage":
        out = [{"template": "recap", "title": "A recap reel",
                "why": "There is little talking here, so it works as "
                       "footage cut to music rather than as captions.",
                "preset": {}},
               _one_piece(dur, why="If the few words matter, keep them and "
                                   "caption them.")]
    else:
        out = [_one_piece(dur, why="A tidy, captioned cut is the safe start.")]

    if out:
        out[0]["recommended"] = True
    return out


# ---- several videos at once ------------------------------------------------
# One clip can be read on its own. Several raise a question no single clip
# answers: are these the same people in one sitting, or different people?
# That is what separates a Session from Interviews, and it is the one thing
# here a model is asked -- once, with one frame from each clip.

# The templates that take more than one video.
MULTI_TEMPLATES = ("interviews", "session", "recap", "compilation")

# Recap material is footage: this share of the clips with little talking
# makes the set a recap rather than something to caption.
MOSTLY_FOOTAGE = 0.6

PEOPLE_ACROSS = ("same", "host_same", "different", "unclear")


def together_prompt(count: int) -> str:
    """What to ask about one frame from each of *count* clips."""
    return (
        f"You are shown {count} pictures. Each is one frame from a different "
        "video clip. The label 'Frame at N.00s' is the CLIP NUMBER N, not a "
        "time. Compare who is in them and where they are.\n"
        "Reply as JSON only:\n"
        '{"people": "same" | "host_same" | "different" | "unclear",\n'
        ' "place": "same" | "different" | "unclear",\n'
        ' "note": "one plain sentence on what the clips have in common"}\n'
        "people = same: the same person, or the same group, is the subject of "
        "every clip (one sitting recorded as several takes).\n"
        "people = host_same: one person recurs (an interviewer or host) but "
        "the person they are with changes from clip to clip.\n"
        "people = different: each clip has different people.\n"
        "people = unclear: nobody is visible, or you cannot tell.\n"
        "Judge by faces, hair, clothing and build. Do not name anyone."
    )


def normalize_together(raw) -> dict | None:
    """The model's answer, kept only if it is one of the answers offered."""
    if not isinstance(raw, dict):
        return None
    people = str(raw.get("people") or "").strip().lower()
    place = str(raw.get("place") or "").strip().lower()
    if people not in PEOPLE_ACROSS:
        return None
    return {"people": people,
            "place": place if place in ("same", "different") else "unclear",
            "note": " ".join(str(raw.get("note") or "").split())[:240]}


def _suggest_several(clips: list, verdicts: list, together: dict | None) -> tuple:
    n = len(clips)
    quiet = [v for v in verdicts if v["kind"] == "footage"]
    talking = n - len(quiet)
    total = sum(float(c.get("duration") or 0.0) for c in clips)
    looked = sum(1 for c in clips if c.get("looked"))
    people = (together or {}).get("people")

    facts = [f"{n} videos"]
    if total:
        facts.append(_minutes(total) + " in total")
    if quiet and talking:
        facts.append(f"{talking} with talking, {len(quiet)} mostly footage")
    elif quiet:
        facts.append("little or no talking in any of them")

    based_on = []
    if looked:
        based_on.append("the picture")
    if any(c.get("words") for c in clips):
        based_on.append("the transcripts")
    if people and people != "unclear":
        based_on.append("a frame from each compared side by side")
    missing = []
    if looked < n:
        missing.append("The picture could not be looked at for "
                       + ("any of them" if not looked else f"{n - looked} of them")
                       + ", so those are from the words alone.")

    interviews = {
        "template": "interviews", "title": "One reel from all of them",
        "why": "Different people answering: the strongest answers from each, "
               "grouped into one piece.",
        "preset": {"target_sec": int(_clamp(_round_to(20.0 * talking, 5), 30, 180)),
                   "arrange": "topic"}}
    session = {
        "template": "session", "title": "One piece from the takes",
        "why": "The same people throughout: treated as one sitting, with "
               "repeated takes dropped and the through-line kept.",
        "preset": {"target_sec": int(_clamp(_round_to(total * 0.4, 5), 30, 300)),
                   "drop_retakes": True}}
    recap = {
        "template": "recap", "title": "A recap reel",
        "why": "Mostly footage with little talking, so it works cut to music "
               "rather than captioned.",
        "preset": {}}

    if n and len(quiet) >= MOSTLY_FOOTAGE * n:
        kind, label = "several_footage", "Event footage"
        confidence = "medium" if looked >= len(quiet) else "low"
        suggestions = [recap] + ([interviews] if talking >= 2 else [])
    elif people == "same":
        kind, label, confidence = "several_session", "One sitting, several takes", "medium"
        suggestions = [session, interviews]
    elif people in ("different", "host_same"):
        kind, confidence = "several_interviews", "medium"
        label = ("Interviews by the same host" if people == "host_same"
                 else "Different people talking")
        suggestions = [interviews, session]
    else:
        # Nothing said whether these are the same people. Different people
        # is the commoner reason to add several talking videos at once, so
        # that is offered first -- as a guess, and labelled as one.
        kind, label, confidence = "several", f"{n} videos with talking", "low"
        suggestions = [interviews, session]
        missing.append("It could not be told whether these are the same "
                       "people or different people, so the first option is "
                       "a guess.")

    suggestions[0]["recommended"] = True
    detected = {"kind": kind, "label": label, "confidence": confidence,
                "facts": facts, "based_on": based_on, "missing": missing,
                "summary": (together or {}).get("note") or ""}
    return detected, suggestions


def suggest(clips: list, together: dict | None = None) -> dict:
    """The whole answer for what was added.

    One video is read on its own. Several are read one by one AND as a set:
    *together* is the side-by-side comparison of a frame from each (see
    together_prompt), or None when that could not be made. Every clip keeps
    its own verdict and its own suggestions, so any one of them can still be
    taken on its own.
    """
    clips = [c for c in (clips or []) if isinstance(c, dict)]
    if not clips:
        return {"version": VERSION, "clips": [], "detected": None,
                "suggestions": [], "others": list(TEMPLATES), "notes": []}

    verdicts = [detect(c) for c in clips]
    each = [suggest_for_clip(c, v) for c, v in zip(clips, verdicts)]
    if len(clips) == 1:
        detected, suggestions = verdicts[0], each[0]
        every = TEMPLATES
    else:
        detected, suggestions = _suggest_several(clips, verdicts, together)
        # The one-video templates are reached through each clip, not here:
        # offering "Shorts" for five videos would quietly use only the first.
        every = MULTI_TEMPLATES

    used = {s["template"] for s in suggestions}
    return {
        "version": VERSION,
        "clips": [dict(c, verdict=v, suggestions=s)
                  for c, v, s in zip(clips, verdicts, each)],
        "detected": detected,
        "suggestions": suggestions,
        "others": [t for t in every if t not in used],
        "notes": [],
    }


# ---- Short clips out of one video, from the words alone ---------------------
#
# What the model is asked for when there is one, and what is offered when
# there is not: every clip starts and ends on a whole sentence, and in an
# interview every clip is an answer.

def _sentences(words: list | None) -> list[dict]:
    out, cur, prev_end = [], [], None
    for w in words or []:
        if not isinstance(w, dict):
            continue
        text = str(w.get("word") or w.get("text") or "").strip()
        if not text:
            continue
        a = _num(w.get("start"))
        cur.append((a, max(a, _num(w.get("end"))), text))
        if text[-1:] in ".?!":
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    sents = []
    for run in out:
        start, end = run[0][0], run[-1][1]
        sents.append({"start": start, "end": end, "n": len(run),
                      "text": " ".join(t for _, _, t in run),
                      "question": run[-1][2].endswith("?"),
                      "gap": (start - prev_end) if prev_end is not None else 0.0})
        prev_end = end
    return sents


def propose_shorts(words: list | None, *, count: int = 5, clip_sec: float = 35) -> list[dict]:
    """Up to `count` clips of about `clip_sec`, earliest first.

    With questions in it, each clip is the answer to one. Without, each
    starts where a new thought starts -- after a pause -- and they are
    spread across the whole video rather than taken from its first minute.
    """
    sents = _sentences(words)
    if not sents:
        return []
    count = int(_clamp(count, 1, 12))
    clip_sec = float(_clamp(clip_sec, 5, 180))

    def run_from(i: int, stop: int) -> int:
        j = i
        while j + 1 < stop and sents[j + 1]["end"] - sents[i]["start"] <= clip_sec + 2:
            j += 1
        return j

    cands = []
    asked = [i for i, s in enumerate(sents) if s["question"] and s["n"] >= 3]
    if len(asked) >= 2:
        for k, qi in enumerate(asked):
            a = qi + 1
            stop = asked[k + 1] if k + 1 < len(asked) else len(sents)
            if a >= stop:
                continue
            j = run_from(a, stop)
            dur = sents[j]["end"] - sents[a]["start"]
            # A whole answer that is shorter than asked for is still a
            # clip; a one-line reply is not.
            if dur < max(4.0, min(12.0, clip_sec * 0.3)):
                continue
            cands.append({"a": a, "j": j, "dur": dur, "title": sents[qi]["text"],
                          "reason": "The answer to a question, kept whole: it starts on the "
                                    "answer's first sentence and ends on a full stop."})
        cands.sort(key=lambda c: (-min(c["dur"], clip_sec), sents[c["a"]]["start"]))
    else:
        total = max(1.0, sents[-1]["end"] - sents[0]["start"])
        band = total / count
        starts = [i for i, s in enumerate(sents) if i == 0 or s["gap"] >= 0.7]
        if len(starts) < count:
            starts = list(range(len(sents)))
        best: dict[int, dict] = {}
        for i in starts:
            j = run_from(i, len(sents))
            dur = sents[j]["end"] - sents[i]["start"]
            if dur < min(clip_sec * 0.5, total * 0.5):
                continue
            slot = min(count - 1, int((sents[i]["start"] - sents[0]["start"]) / band))
            c = {"a": i, "j": j, "dur": dur,
                 "title": " ".join(sents[i]["text"].split()[:7]).rstrip(",.;:"),
                 "reason": "Starts where a new thought starts, after a pause, and ends "
                           "on a full stop."}
            if slot not in best or dur > best[slot]["dur"] + 1.0:
                best[slot] = c
        cands = [best[k] for k in sorted(best)]

    picked: list[dict] = []
    for c in cands:
        a0, a1 = sents[c["a"]]["start"], sents[c["j"]]["end"]
        if any(a0 < q["end_time"] and q["start_time"] < a1 for q in picked):
            continue
        picked.append({
            "start_time": round(a0, 2), "end_time": round(a1, 2),
            "hook_start_time": round(a0, 2), "hook_end_time": round(min(a1, a0 + 5.0), 2),
            "hook_quote": sents[c["a"]]["text"][:300], "title": c["title"][:120],
            "reason": c["reason"], "viral_score": 0, "category": "",
            "suggested_headline": "",
        })
        if len(picked) >= count:
            break
    picked.sort(key=lambda c: c["start_time"])
    return picked
