"""Who says each line, asked of a model that can hear.

The voice analyser hears sound and nothing else: not what is being said,
not who is on screen. Music under the talking sounds like more voices to
it, and every rule written around it since has been a patch on one
symptom. A person settling the same question listens, looks, and follows
the conversation, all at once.

So that is what is asked for here. The recording itself goes to a model
that takes sound (and, for a short clip, the picture), together with the
transcript cut into numbered lines, and the only question is who says each
line. The times stay the transcript's own -- the model is good at "who"
and loose about "when", so it is never asked when.

The voice analyser still runs, once, as a second opinion. Where the two
name different people for a line, the line is marked to be checked by eye.

This module is the rules only: cutting the lines, writing the question,
reading the answer, and comparing the two witnesses. No network, no files.
The call itself lives in app.py.
"""
from __future__ import annotations

import re

import speaker_tidy

VERSION = 1

# Marks a segment as made here, so the stamping path can tell it from one
# the voice analyser made and leave it exactly as it is.
SRC = "listen"

# A line longer than this is cut at its longest pause. Short lines are what
# make the answer precise: a turn can only change between lines, or at a
# word the model names inside one.
MAX_LINE_WORDS = 8

# The answer has to account for at least this share of the lines. Less,
# and it was not listening to this transcript.
COVERAGE = 0.9

# Long recordings go in parts. Each part repeats the end of the one before,
# already labelled, so the same person keeps the same letter.
PART_SECONDS = 360.0
PART_REPEAT_SECONDS = 30.0

_LETTER = re.compile(r"^[A-Z]{1,2}$")
_WHERE = ("left", "right", "centre", "offscreen", "unknown")


def _num(v, default=0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _text(w) -> str:
    return str(w.get("word") or w.get("text") or "").strip()


def _plain(s) -> str:
    return re.sub(r"[^a-z0-9']+", "", str(s or "").lower())


# ---- the lines ----

def _cut(words: list, idx: list) -> list[list[int]]:
    """One phrase as lines of at most MAX_LINE_WORDS, cut at the longest
    pause that leaves two words or more on each side."""
    if len(idx) <= MAX_LINE_WORDS:
        return [idx]
    best, best_gap = None, -1.0
    mid = len(idx) / 2.0
    for k in range(2, len(idx) - 1):
        gap = _num(words[idx[k]].get("start")) - _num(words[idx[k - 1]].get("end"))
        # Between equal pauses, the one nearest the middle.
        if gap > best_gap + 1e-6 or (abs(gap - best_gap) <= 1e-6 and best is not None
                                     and abs(k - mid) < abs(best - mid)):
            best, best_gap = k, gap
    if best is None:
        return [idx]
    return _cut(words, idx[:best]) + _cut(words, idx[best:])


def lines(words: list) -> list[dict]:
    """The transcript as numbered lines: [{n, idx, start, end, text}].

    ``idx`` is the positions of the line's words in *words*. Numbering
    starts at 1 and has no holes.
    """
    out: list[dict] = []
    for phrase in speaker_tidy.phrases(words):
        for idx in _cut(words, phrase):
            text = " ".join(t for t in (_text(words[i]) for i in idx) if t)
            if not text:
                continue
            out.append({
                "n": len(out) + 1,
                "idx": list(idx),
                "start": _num(words[idx[0]].get("start")),
                "end": max(_num(words[i].get("end")) for i in idx),
                "text": text,
            })
    return out


def parts(lines_: list, *, length: float = PART_SECONDS,
          repeat: float = PART_REPEAT_SECONDS) -> list[dict]:
    """Split a long recording: [{start, end, lines, repeated}].

    ``lines`` are the line dicts the part covers. ``repeated`` is how many
    of them, at the front, were already covered by the part before. A
    recording that is not much longer than one part is left whole.
    """
    if not lines_:
        return []
    first, last = lines_[0]["start"], lines_[-1]["end"]
    if last - first <= length * 1.25:
        return [{"start": first, "end": last, "lines": list(lines_), "repeated": 0}]
    out: list[dict] = []
    i = 0
    repeated = 0
    while i < len(lines_):
        j = i
        while j + 1 < len(lines_) and lines_[j + 1]["end"] - lines_[i]["start"] <= length:
            j += 1
        # A short tail is not worth a call of its own.
        if j + 1 < len(lines_) and last - lines_[j + 1]["start"] < length * 0.25:
            j = len(lines_) - 1
        chunk = lines_[i:j + 1]
        out.append({"start": chunk[0]["start"], "end": chunk[-1]["end"],
                    "lines": chunk, "repeated": repeated})
        if j + 1 >= len(lines_):
            break
        # Start the next part where the last `repeat` seconds of this one begin.
        k = j
        while k > i + 1 and chunk[-1]["end"] - lines_[k - 1]["start"] <= repeat:
            k -= 1
        if k <= i:
            # One line longer than the whole repeat: no overlap, move on.
            k = j + 1
        repeated = j - k + 1
        i = k
    return out


# ---- the question ----

def _clock(t: float) -> str:
    t = max(0.0, t)
    return f"{int(t // 60)}:{t % 60:04.1f}"


def prompt(lines_: list, *, picture: bool, offset: float = 0.0,
           known: dict | None = None, on_screen: str = "",
           exact: int | None = None, most: int | None = None) -> str:
    """The question for one recording (or one part of one).

    *offset* is where this recording starts on the transcript's clock, so
    the times printed beside each line are times in what the model hears.
    *known* carries the people and the lines already decided by the part
    before: {"people": [{id, description}], "who": {n: letter}}.
    """
    first, last = lines_[0]["n"], lines_[-1]["n"]
    hear = "the recording (sound and picture)" if picture else "the recording (sound only)"
    out = [
        f"You are given {hear} and its transcript, cut into numbered lines. "
        "The time beside each line is when it starts in the recording.",
        "",
        "Decide WHO SAYS EACH LINE. Listen to the voices first. "
        + ("Use the picture to confirm: who is on screen, whose mouth is moving, "
           "who holds the microphone. " if picture else "")
        + "Use the sense of the conversation too: a question is usually "
        "answered by someone else, and one person's sentence usually stays theirs.",
        "",
        "Rules:",
        "- Give each person who TALKS a letter. A is the first person heard, "
        "B the next new voice, and so on. One person keeps one letter throughout.",
        "- Only people talking count. Music, a sung backing track, sound effects, "
        "crowd noise and laughter are not people. A line that is only a lyric "
        "or noise goes in \"not_speech\".",
        "- Do not add a person for one odd-sounding line. A voice changes when "
        "someone laughs, shouts or whispers. Add a letter only when you are "
        "sure it is a different person.",
        f"- Cover every line from {first} to {last} exactly once, in order.",
        "- If the speaker changes INSIDE a line, give the line to whoever says "
        "most of it and list it in \"mixed\" with the first word the second "
        "person says, exactly as written.",
        "- Put a line number in \"unsure\" when you could not tell who said it. "
        "Still give your best answer for it in \"turns\".",
    ]
    if exact:
        out.append(f"- The editor says exactly {int(exact)} "
                   f"{'person talks' if int(exact) == 1 else 'people talk'} "
                   "in this recording.")
    elif most:
        out.append(f"- The editor says no more than {int(most)} people talk "
                   "in this recording.")
    if known and (known.get("people") or known.get("who")):
        out += ["", "ALREADY DECIDED from the part of this recording just before:"]
        for p in known.get("people") or []:
            desc = str(p.get("description") or "").strip()
            out.append(f"  {p.get('id')}: {desc or 'no description'}")
        said = [(n, who) for n, who in sorted((known.get("who") or {}).items())
                if first <= int(n) <= last and who]
        if said:
            out.append("  The first lines here were in that part too. They were said by: "
                       + ", ".join(f"{n} {who}" for n, who in said) + ".")
        out.append("  Keep the same letter for the same person. Use a new "
                   "letter only for a voice not in this list.")
    if on_screen.strip():
        out += ["", "WHAT IS ON SCREEN (from still frames, for reference):",
                on_screen.strip()]
    out += [
        "",
        "Reply with JSON only, in this shape:",
        '{"people": [{"id": "A", "description": "voice, and look if seen", '
        '"where": "left|right|centre|offscreen|unknown"}],',
        ' "turns": [{"who": "A", "from": 1, "to": 4}, {"who": "B", "from": 5, "to": 5}],',
        ' "mixed": [{"line": 9, "second": "B", "starts_at": "yeah"}],',
        ' "unsure": [12],',
        ' "not_speech": [20]}',
        "",
        "TRANSCRIPT",
    ]
    for ln in lines_:
        out.append(f"{ln['n']} [{_clock(ln['start'] - offset)}] {ln['text']}")
    return "\n".join(out)


# ---- the answer ----

def _letter(v) -> str | None:
    s = str(v or "").strip().upper()
    if s.startswith("PERSON "):
        s = s[7:].strip()
    return s if _LETTER.match(s) else None


def _ints(v) -> list[int]:
    out = []
    for x in v if isinstance(v, list) else []:
        try:
            out.append(int(x.get("line") if isinstance(x, dict) else x))
        except (TypeError, ValueError):
            continue
    return out


def read(answer, lines_: list) -> dict:
    """Check one answer against the lines it was asked about.

    Returns {"people": [{id, description, where}], "who": {n: letter or
    None}, "unsure": [n], "split": {n: [word position in the line, letter]}}.
    ``who[n] is None`` means the line is not speech.

    Raises ValueError when the answer cannot be used: not the right shape,
    nobody named, or too few of the lines accounted for.
    """
    if not isinstance(answer, dict):
        raise ValueError("the reply was not a JSON object")
    by_n = {ln["n"]: ln for ln in lines_}
    who: dict = {}
    for t in answer.get("turns") if isinstance(answer.get("turns"), list) else []:
        if not isinstance(t, dict):
            continue
        letter = _letter(t.get("who"))
        try:
            a = int(t.get("from", t.get("line")))
            b = int(t.get("to", a) if t.get("to") is not None else a)
        except (TypeError, ValueError):
            continue
        if not letter or b < a:
            continue
        for n in range(a, b + 1):
            if n in by_n:
                who[n] = letter
    quiet = {n for n in _ints(answer.get("not_speech")) if n in by_n}
    for n in quiet:
        who[n] = None
    if not by_n:
        raise ValueError("there were no lines to label")
    # One line skipped in a short clip is a slip, and is filled in below.
    # More than a tenth missing is an answer to some other transcript.
    spare = max(1, int((1.0 - COVERAGE) * len(by_n))) if len(by_n) >= 5 else 0
    if len(by_n) - len(who) > spare:
        raise ValueError(f"the reply covered {len(who)} of {len(by_n)} lines")
    unsure = {n for n in _ints(answer.get("unsure")) if n in by_n and n not in quiet}

    # A line left out takes the speaker of the line before it (or after, at
    # the very start), and is marked: it is a guess.
    order = [ln["n"] for ln in lines_]
    for pos, n in enumerate(order):
        if n in who:
            continue
        near = None
        for m in reversed(order[:pos]):
            if who.get(m):
                near = who[m]
                break
        if near is None:
            for m in order[pos + 1:]:
                if who.get(m):
                    near = who[m]
                    break
        who[n] = near
        if near:
            unsure.add(n)

    spoke = [w for w in who.values() if w]
    if not spoke:
        raise ValueError("the reply named nobody talking")

    split: dict = {}
    for m in answer.get("mixed") if isinstance(answer.get("mixed"), list) else []:
        if not isinstance(m, dict):
            continue
        try:
            n = int(m.get("line"))
        except (TypeError, ValueError):
            continue
        second = _letter(m.get("second"))
        if n not in by_n or not second or not who.get(n) or second == who[n]:
            continue
        want = _plain(str(m.get("starts_at") or "").split(" ")[0])
        toks = [_plain(t) for t in by_n[n]["text"].split(" ")]
        # Not the first word: then the whole line would be theirs.
        at = next((k for k in range(1, len(toks)) if want and toks[k] == want), None)
        if at is None or len(toks) != len(by_n[n]["idx"]):
            unsure.add(n)         # they changed over somewhere in here
        else:
            split[n] = [at, second]

    named: dict = {}
    for p in answer.get("people") if isinstance(answer.get("people"), list) else []:
        if not isinstance(p, dict):
            continue
        letter = _letter(p.get("id"))
        if not letter or letter in named:
            continue
        where = str(p.get("where") or "").strip().lower().replace("center", "centre")
        named[letter] = {
            "id": letter,
            "description": " ".join(str(p.get("description") or "").split())[:160],
            "where": where if where in _WHERE else "unknown",
        }
    used = []
    for n in order:
        for letter in (who.get(n), (split.get(n) or [None, None])[1]):
            if letter and letter not in used:
                used.append(letter)
    people = [named.get(x) or {"id": x, "description": "", "where": "unknown"}
              for x in used]
    return {"people": people, "who": who, "unsure": sorted(unsure), "split": split}


def join(readings: list, parts_: list) -> dict:
    """One reading from the readings of consecutive parts.

    Each part after the first repeats the last lines of the one before.
    Those lines keep the earlier answer, and they are also the check that
    the letters still mean the same people: where a part plainly used a
    different letter for someone already known, its letters are put back.
    """
    if len(readings) != len(parts_) or not readings:
        raise ValueError("a part of the recording was not answered")
    who: dict = {}
    unsure: set = set()
    split: dict = {}
    people: dict = {}
    for reading, part in zip(readings, parts_):
        votes: dict = {}
        for ln in part["lines"]:
            n = ln["n"]
            if n in who and who[n] and reading["who"].get(n):
                pair = votes.setdefault(reading["who"][n], {})
                pair[who[n]] = pair.get(who[n], 0) + 1
        back: dict = {}
        for mine, theirs in votes.items():
            best = max(theirs, key=lambda k: theirs[k])
            if best != mine and theirs[best] > theirs.get(mine, 0):
                back[mine] = best
        used_here = {x for x in reading["who"].values() if x} \
            | {s[1] for s in reading["split"].values()}
        taken = set(people) | used_here
        for mine, best in list(back.items()):
            # This part calls an earlier person `mine`. If it ALSO uses
            # `best` for somebody, that somebody is not who `best` was.
            if best in back or best not in used_here or best in votes:
                continue
            if mine in people and mine not in back.values():
                back[best] = mine             # the two letters were swapped
            else:
                fresh = next(c for c in map(chr, range(65, 91)) if c not in taken)
                back[best] = fresh            # a new person
                taken.add(fresh)
        say = lambda x: back.get(x, x) if x else x      # noqa: E731
        for p in reading["people"]:
            letter = say(p["id"])
            if letter not in people or not people[letter].get("description"):
                people[letter] = dict(p, id=letter)
        for ln in part["lines"]:
            n = ln["n"]
            if n in who:
                continue          # the earlier part heard it in context
            who[n] = say(reading["who"].get(n))
            if n in reading["unsure"]:
                unsure.add(n)
            if n in reading["split"]:
                at, second = reading["split"][n]
                split[n] = [at, say(second)]
    used = []
    for n in sorted(who):
        for letter in (who[n], (split.get(n) or [None, None])[1]):
            if letter and letter not in used:
                used.append(letter)
    return {"people": [people.get(x) or {"id": x, "description": "", "where": "unknown"}
                       for x in used],
            "who": who, "unsure": sorted(unsure), "split": split}


# ---- onto the words ----

def per_word(words: list, lines_: list, reading: dict) -> tuple[list, list, dict]:
    """(label per word, check per word, {letter: label}).

    The two lists are as long as *words*. People are named in the order
    they first speak, as SPEAKER_00, SPEAKER_01, ... -- the same convention
    the voice analyser's answer is given.
    """
    letters: list = [None] * len(words)
    checks: list = [False] * len(words)
    unsure = set(reading.get("unsure") or [])
    who = {int(k): v for k, v in (reading.get("who") or {}).items()}
    split = {int(k): v for k, v in (reading.get("split") or {}).items()}
    for ln in lines_:
        n = ln["n"]
        first = who.get(n)
        at, second = split.get(n) or (None, None)
        for pos, i in enumerate(ln["idx"]):
            letters[i] = second if (at is not None and pos >= at) else first
            checks[i] = n in unsure and letters[i] is not None
    names: dict = {}
    for x in letters:
        if x and x not in names:
            names[x] = f"SPEAKER_{len(names):02d}"
    return [names.get(x) for x in letters], checks, names


def compare(words: list, lines_: list, heard: list, voice_words: list) -> dict:
    """Set the listener's answer beside the voice analyser's.

    *heard* is the label per word from the listener. *voice_words* is the
    same words as the voice analyser labelled them. The two use different
    names for the same people, so each voice label is first matched to the
    person it mostly coincides with.

    A line is a DISAGREEMENT only when the voice analyser tells the two
    people apart at all -- it has a voice of its own for each -- and still
    puts the line with the other one. An analyser that heard one voice
    where there are two disagrees about the count, not about any line.

    Returns {"agree", "differ", "silent", "lines": [n, ...] that differ,
    "voice_people": how many voices the analyser had}.
    """
    length = lambda i: max(0.05, _num(words[i].get("end")) - _num(words[i].get("start")))  # noqa: E731
    vlab = [(w.get("speaker") if isinstance(w, dict) else None) or None
            for w in voice_words]
    if len(vlab) != len(words):
        vlab = [None] * len(words)
    both: dict = {}
    for i, (h, v) in enumerate(zip(heard, vlab)):
        if h and v:
            row = both.setdefault(v, {})
            row[h] = row.get(h, 0.0) + length(i)
    is_person = {v: max(row, key=lambda k: row[k]) for v, row in both.items()}
    told_apart = set(is_person.values())
    agree = differ = silent = 0
    off: list = []
    for ln in lines_:
        h_tot: dict = {}
        v_tot: dict = {}
        for i in ln["idx"]:
            if heard[i]:
                h_tot[heard[i]] = h_tot.get(heard[i], 0.0) + length(i)
            if vlab[i]:
                v_tot[vlab[i]] = v_tot.get(vlab[i], 0.0) + length(i)
        if not h_tot:
            continue
        h = max(h_tot, key=lambda k: h_tot[k])
        if not v_tot:
            silent += 1
            continue
        said = is_person.get(max(v_tot, key=lambda k: v_tot[k]))
        if said == h:
            agree += 1
        elif said and h in told_apart:
            differ += 1
            off.append(ln["n"])
        else:
            silent += 1
    return {"agree": agree, "differ": differ, "silent": silent, "lines": off,
            "voice_people": len({v for v in vlab if v}),
            "voice_is": is_person}


def segments(words: list, labels: list, checks: list) -> list[dict]:
    """Turns as [{start, end, speaker, src, check?}], made from the words.

    One segment per unbroken run of words with the same speaker and the
    same check mark. Neighbouring segments never overlap, so each word's
    midpoint falls in its own segment and stamping the words back from
    these gives exactly *labels* again.
    """
    runs: list[dict] = []
    for i, w in enumerate(words):
        if not isinstance(w, dict) or not labels[i]:
            if runs:
                runs[-1]["open"] = False
            continue
        a, b = _num(w.get("start")), max(_num(w.get("end")), _num(w.get("start")))
        cur = runs[-1] if runs else None
        if cur and cur["open"] and cur["speaker"] == labels[i] \
                and cur["check"] == bool(checks[i]):
            cur["end"] = max(cur["end"], b)
            cur["last_mid"] = (a + b) / 2.0
        else:
            if cur:
                cur["open"] = False
            runs.append({"start": a, "end": b, "speaker": labels[i],
                         "check": bool(checks[i]), "open": True,
                         "first_mid": (a + b) / 2.0, "last_mid": (a + b) / 2.0})
    for prev, nxt in zip(runs, runs[1:]):
        if prev["end"] > nxt["start"]:
            cut = (prev["last_mid"] + nxt["first_mid"]) / 2.0
            prev["end"] = nxt["start"] = cut
    out = []
    for r in runs:
        if r["end"] < r["start"]:
            r["end"] = r["start"]
        seg = {"start": round(r["start"], 3), "end": round(r["end"], 3),
               "speaker": r["speaker"], "src": SRC}
        if r["check"]:
            seg["check"] = True
        out.append(seg)
    return out


def made_these(segs) -> bool:
    """True when every segment was made by the listener."""
    segs = [s for s in (segs or []) if isinstance(s, dict)]
    return bool(segs) and all(s.get("src") == SRC for s in segs)


def stamp(words: list, segs: list) -> list:
    """Copies of *words* labelled from the listener's segments, exactly.

    Unlike the voice analyser's segments these are not smoothed or filled:
    a word outside every turn (a lyric, a noise) was heard and judged not
    to be anyone talking, and stays unlabelled.
    """
    spans = sorted(((_num(s.get("start")), _num(s.get("end")),
                     s.get("speaker"), bool(s.get("check")))
                    for s in segs or [] if isinstance(s, dict) and s.get("speaker")),
                   key=lambda s: s[0])
    out = []
    for w in words or []:
        if not isinstance(w, dict):
            out.append(w)
            continue
        nw = dict(w)
        mid = (_num(nw.get("start")) + _num(nw.get("end"))) / 2.0
        hit = next((s for s in spans if s[0] - 1e-6 <= mid <= s[1] + 1e-6), None)
        if hit:
            nw["speaker"] = hit[2]
            if hit[3]:
                nw["spk_check"] = True
            else:
                nw.pop("spk_check", None)
        else:
            nw.pop("speaker", None)
            nw.pop("spk_check", None)
        out.append(nw)
    return out
