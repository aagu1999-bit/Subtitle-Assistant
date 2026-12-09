"""Who said it, checked against the words.

The voice analyser hears sound, not sentences. Over music or a sound
effect it will hand half a second in the middle of somebody's sentence to
another voice, or to a voice of its own, and each of those used to reach
the page as a change of speaker and -- when the stray voice was new -- as
one more person in the count. A thirty-second clip of two people came back
as four that way.

The transcript knows something the analyser does not: where the phrases
are. People take turns at a pause or at the end of a sentence. A change of
speaker in the middle of a phrase, with no pause on either side, lasting a
word or two, is the analyser slipping -- not a second person.

So the words are the second witness:

* ``settle`` gives each phrase to whoever holds most of it, and keeps a
  mid-phrase change only when the other voice holds a real run of words.
* ``people`` is then simply who still holds words. A voice that never
  holds a phrase of its own is not a person; neither is one that says
  nothing at all (music, a laugh, a whoosh).
* ``follow_words`` moves the analyser's own segments to agree, so the
  picture cuts and the per-person seconds tell the same story as the
  transcript.

Pure rules: no model, no files. Everything takes and returns plain lists.
"""
from __future__ import annotations

# A gap this long between two words is a breath: a place a turn can change.
PAUSE = 0.45
# A change of voice inside a phrase is believed only when the other voice
# holds at least this many words in a row, over at least this long.
RUN_WORDS = 5
RUN_SECONDS = 1.5
# Across the whole clip, a voice holding less than BOTH of these has not
# said enough to be somebody: one stray word is not a person.
MIN_WORDS = 2
MIN_SECONDS = 0.6
# Below this many labelled words there is too little transcript to judge
# the analyser by, and its answer is left alone.
MIN_EVIDENCE_WORDS = 8

_SENTENCE_END = ".?!…"
_CLOSERS = "\"')]}”’"


def _num(v, default=0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _text(w) -> str:
    return str(w.get("word") or w.get("text") or "").strip()


def _ends_sentence(w) -> bool:
    return _text(w).rstrip(_CLOSERS)[-1:] in _SENTENCE_END and bool(_text(w))


def phrases(words: list) -> list[list[int]]:
    """Word indices grouped into phrases: a run with no pause and no
    sentence end inside it."""
    out: list[list[int]] = []
    cur: list[int] = []
    prev = None
    for i, w in enumerate(words or []):
        if not isinstance(w, dict):
            continue
        if cur and prev is not None and \
                _num(w.get("start")) - _num(prev.get("end")) >= PAUSE:
            out.append(cur)
            cur = []
        cur.append(i)
        prev = w
        if _ends_sentence(w):
            out.append(cur)
            cur = []
            prev = None
    if cur:
        out.append(cur)
    return out


def _length(words: list, idxs: list) -> float:
    return sum(max(0.0, _num(words[i].get("end")) - _num(words[i].get("start")))
               for i in idxs)


def settle(words: list) -> list:
    """The same words, with each phrase given to whoever holds most of it.

    A run of another voice inside the phrase survives only when it is long
    enough to be someone actually talking (RUN_WORDS in a row over
    RUN_SECONDS). A word the analyser left unlabelled takes the phrase's
    speaker when the words either side of it, inside the phrase, agree --
    never when it sits between two different people.

    Returns copies; the input is not touched.
    """
    out = [dict(w) if isinstance(w, dict) else w for w in (words or [])]
    for ph in phrases(out):
        runs: list[list] = []            # [speaker, [labelled word indices]]
        for i in ph:
            spk = out[i].get("speaker")
            if not spk:
                continue
            if runs and runs[-1][0] == spk:
                runs[-1][1].append(i)
            else:
                runs.append([spk, [i]])
        if not runs:
            continue
        if len(runs) > 1:
            held: dict = {}
            for spk, idxs in runs:
                held[spk] = held.get(spk, 0.0) + _length(out, idxs)
            first = {}
            for spk, idxs in runs:
                first.setdefault(spk, idxs[0])
            owner = max(held, key=lambda k: (held[k], -first[k]))
            for run in runs:
                spk, idxs = run
                if spk == owner:
                    continue
                span = _num(out[idxs[-1]].get("end")) - _num(out[idxs[0]].get("start"))
                if len(idxs) >= RUN_WORDS and span >= RUN_SECONDS:
                    continue             # a real stretch of someone else
                for i in idxs:
                    out[i]["speaker"] = owner
        # Fill the holes the analyser left, where there is nothing to get wrong.
        labelled = [i for i in ph if out[i].get("speaker")]
        for i in ph:
            if out[i].get("speaker"):
                continue
            before = [j for j in labelled if j < i]
            after = [j for j in labelled if j > i]
            a = out[before[-1]]["speaker"] if before else None
            b = out[after[0]]["speaker"] if after else None
            if a and b and a != b:
                continue
            if a or b:
                out[i]["speaker"] = a or b
    return out


def holdings(words: list) -> dict:
    """{speaker: (words held, seconds of them)}."""
    out: dict = {}
    for w in words or []:
        if not isinstance(w, dict) or not w.get("speaker"):
            continue
        n, sec = out.get(w["speaker"], (0, 0.0))
        out[w["speaker"]] = (n + 1, sec + max(
            0.0, _num(w.get("end")) - _num(w.get("start"))))
    return out


def tidy(words: list) -> list:
    """``settle``, then hand a voice that holds next to nothing to its
    neighbour. Somebody always remains."""
    out = settle(words)
    held = holdings(out)
    if len(held) < 2:
        return out
    weak = {spk for spk, (n, sec) in held.items()
            if n < MIN_WORDS and sec < MIN_SECONDS}
    if not weak or len(weak) == len(held):
        return out
    last = None
    pending: list[int] = []
    for i, w in enumerate(out):
        if not isinstance(w, dict) or not w.get("speaker"):
            continue
        if w["speaker"] in weak:
            if last is not None:
                w["speaker"] = last
            else:
                pending.append(i)
            continue
        last = w["speaker"]
        for j in pending:
            out[j]["speaker"] = last
        pending = []
    return out


def people(words: list) -> list:
    """Who holds words, most first. Call on words that were ``tidy``-ed."""
    held = holdings(words)
    return sorted(held, key=lambda k: (-held[k][1], str(k)))


def enough_to_judge(words: list) -> bool:
    return sum(1 for w in (words or [])
               if isinstance(w, dict) and w.get("speaker")) >= MIN_EVIDENCE_WORDS


def follow_words(segments: list, words: list) -> tuple:
    """Move a segment to the speaker its words were settled on.

    Only when every word inside the segment agrees on ONE other speaker:
    that is the half-second in the middle of a sentence. A segment holding
    words of two people, or no words at all, is left as it is. So is one
    that runs alongside a segment of that other speaker: two voices at
    once is a real thing (it is drawn as a split screen), and the words
    cannot say which of the two was also talking.

    One speaker's segments that now touch are joined, because two live
    segments of the same person read downstream as that person talking
    over themselves.

    Returns (segments, how many were moved).
    """
    mids = []
    for w in words or []:
        if not isinstance(w, dict) or not w.get("speaker"):
            continue
        mids.append(((_num(w.get("start")) + _num(w.get("end"))) / 2.0,
                     w["speaker"]))
    segs = sorted((dict(s) for s in (segments or []) if s.get("speaker")),
                  key=lambda s: (_num(s.get("start")), _num(s.get("end"))))
    was = [(_num(s.get("start")), _num(s.get("end")), s["speaker"]) for s in segs]
    moved = 0
    for k, seg in enumerate(segs):
        a, b = _num(seg.get("start")), _num(seg.get("end"))
        inside = {spk for mid, spk in mids if a <= mid <= b}
        if len(inside) != 1:
            continue
        (spk,) = inside
        if spk == seg["speaker"]:
            continue
        if any(j != k and who == spk and min(b, d) - max(a, c) > 0.05
               for j, (c, d, who) in enumerate(was)):
            continue
        seg["speaker"] = spk
        moved += 1
    if not moved:
        return segs, 0
    out: list = []
    last_by_spk: dict = {}
    for seg in segs:
        prev = last_by_spk.get(seg["speaker"])
        if prev is not None and _num(seg["start"]) <= _num(prev["end"]):
            prev["end"] = max(_num(prev["end"]), _num(seg["end"]))
            continue
        out.append(seg)
        last_by_spk[seg["speaker"]] = seg
    out.sort(key=lambda s: _num(s["start"]))
    return out, moved
