"""Who is in this video: how many people, and what they are called.

Three things already know part of the answer and none knows all of it:

  - the picture (clip_brief.py) sees how many people are on screen, but not
    their names;
  - the speaker analysis hears how many voices there are and numbers them
    SPEAKER_00, SPEAKER_01 -- no names, and no idea who is the guest;
  - the transcript is where the names actually are: "I'm here with Monique
    Kai", "my name is Dre".

This reads the names out of the words, attaches each to a voice where the
words make that certain, and puts the three counts side by side so a
disagreement is shown rather than averaged away.

The rules here are deliberately narrow. A name is only taken from a phrase
that introduces a person, so a place or a brand said in passing is not
mistaken for one. A model may add people the rules missed, but only a name
that is literally in the transcript is kept: nothing here can invent a
person.

No Flask, no HTTP, no files: words in, people out.
"""
from __future__ import annotations

import re

VERSION = 1

# A voice needs this share of the words to count as a person. The same floor
# the speaker analysis and path_suggest use.
MIN_VOICE_SHARE = 0.04
# After "I'm here with X", X is whoever speaks next -- if they do so soon.
REPLY_WITHIN_S = 25.0
REPLY_MIN_WORDS = 3

ROLES = ("host", "guest", "subject")

_EDGE = " \t\r\n\"'“”‘’()[]{}<>…-–—"
_END = ".,!?;:"

# Capitalised words that are not a person's name.
_NOT_NAMES = {
    "i", "i'm", "i've", "i'll", "i'd", "im", "the", "a", "an", "and", "but", "so", "or",
    "we", "we're", "we've", "you", "you're", "he", "she", "they", "it", "it's", "this",
    "that", "these", "those", "my", "our", "your", "his", "her", "their", "yes", "yeah",
    "no", "okay", "ok", "well", "hey", "hi", "hello", "today", "tonight", "tomorrow",
    "now", "here", "there", "what", "who", "how", "why", "when", "where", "which",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "january", "february", "march", "april", "june", "july", "august", "september",
    "october", "november", "december", "god", "lord", "american", "african", "black",
    "white", "nigerian", "ghanaian", "british", "english", "french", "spanish",
    "mexican", "canadian", "jamaican", "haitian", "latino", "latina", "asian", "indian",
    "chinese", "korean", "japanese", "italian", "german", "irish", "christian",
    "muslim", "jewish", "catholic", "instagram", "tiktok", "youtube", "facebook",
    "twitter", "linkedin", "google", "everybody", "everyone", "guys", "y'all", "yall",
    "back", "live", "just", "really", "super", "not", "also", "still", "very", "going",
    "gonna", "excited", "happy", "glad", "thrilled", "honored", "proud", "sorry",
}
# Words between the introducing phrase and the name: "here with my good
# friend Monique", "joined by the one and only Dre".
_FILLERS = {
    "the", "my", "our", "a", "an", "good", "great", "dear", "best", "old", "new",
    "friend", "friends", "man", "girl", "boy", "guy", "guest", "host", "special",
    "one", "and", "only", "amazing", "lovely", "wonderful", "incredible", "beautiful",
    "talented", "legendary", "very", "own", "today", "now", "is", "mr", "mr.", "ms",
    "ms.", "mrs", "mrs.", "miss", "brother", "sister", "colleague", "partner",
    "founder", "owner", "none", "other", "than", "none-other",
}
# Kept as part of what a person is called: "Coach Dre", "Dr. Okafor".
_HONORIFICS = {"coach", "dr", "dr.", "doctor", "pastor", "chef", "dj", "professor",
               "prof", "prof.", "chief", "captain", "reverend", "rev", "rev.", "sir",
               "lady", "queen", "king", "auntie", "uncle", "mama", "papa"}
_ABBREVIATIONS = {"mr", "ms", "mrs", "dr", "st", "prof", "rev", "jr", "sr"}
_PARTICLES = {"de", "da", "del", "della", "di", "la", "le", "van", "von", "bin", "al", "el", "st."}

# Introducing someone else. Longest first so "sitting down with" wins over "with".
_OTHER = [
    ("here", "with"), ("joined", "by"), ("joining", "me"), ("joining", "us"),
    ("sitting", "down", "with"), ("sat", "down", "with"), ("talking", "with"),
    ("talking", "to"), ("speaking", "with"), ("speaking", "to"), ("chatting", "with"),
    ("catching", "up", "with"), ("hanging", "out", "with"), ("hanging", "with"),
    ("please", "welcome"), ("my", "guest", "is"), ("my", "guest", "today", "is"),
    ("our", "guest", "is"), ("our", "guest", "today", "is"), ("guest", "today", "is"),
    ("we", "have"), ("we've", "got"), ("we", "got"), ("i", "have"), ("i've", "got"),
    ("i", "got"), ("introduce",), ("introducing",), ("say", "hi", "to"),
    ("say", "hello", "to"), ("say", "what's", "up", "to"), ("welcome",),
    ("standing", "with"), ("standing", "next", "to"), ("next", "to", "me", "is"),
]
# Introducing yourself.
_SELF = [
    ("my", "name", "is"), ("my", "name's",), ("the", "name", "is"), ("i'm",), ("i", "am"),
    ("im",), ("it's", "your", "girl"), ("it's", "your", "boy"), ("it's", "your", "host"),
    ("its", "your", "girl"), ("its", "your", "boy"), ("your", "host"), ("i", "go", "by"),
    ("they", "call", "me"), ("call", "me"), ("this", "is", "your", "girl"),
    ("this", "is", "your", "boy"), ("this", "is", "your", "host"),
]
_OTHER.sort(key=len, reverse=True)
_SELF.sort(key=len, reverse=True)

_JOB_WORDS = {
    "founder", "co-founder", "cofounder", "owner", "co-owner", "ceo", "director",
    "president", "coach", "host", "creator", "author", "head", "manager", "organizer",
    "organiser", "captain", "pastor", "chef", "artist", "designer", "editor",
    "producer", "instructor", "trainer", "teacher", "principal", "member", "leader",
    "ambassador", "curator", "photographer", "stylist", "architect", "engineer",
    "developer", "writer", "singer", "rapper", "comedian", "actor", "actress",
}
_ORG_JOINERS = {"and", "of", "the", "&", "for", "at"}


def _tokens(words: list) -> list:
    out = []
    for w in words or []:
        if not isinstance(w, dict):
            continue
        raw = str(w.get("word") or "").strip()
        if not raw:
            continue
        core = raw.strip(_EDGE + _END)
        if not core:
            continue
        try:
            start = float(w.get("start", 0) or 0)
            end = float(w.get("end", start) or start)
        except (TypeError, ValueError):
            start = end = 0.0
        out.append({
            "raw": raw, "core": core, "low": core.lower().replace("’", "'"),
            # "Ms." and "Dr." end in a full stop without ending anything.
            "ends": (raw.rstrip(_EDGE)[-1:] in _END
                     and core.lower() not in _ABBREVIATIONS),
            "start": start, "end": end,
            "speaker": str(w.get("speaker") or "").strip(),
        })
    return out


def _is_name_token(tok: dict) -> bool:
    core = tok["core"]
    if len(core) < 2 or not core[0].isupper():
        return False
    if tok["low"] in _NOT_NAMES:
        return False
    # "USA", "CEO": a run of capitals is an acronym, not a first name.
    if len(core) >= 3 and core.isupper():
        return False
    return all(ch.isalpha() or ch in "'-." for ch in core)


def _read_name(toks: list, i: int) -> tuple:
    """A name starting at or just after *i*: (name tokens' indexes, next index)."""
    n = len(toks)
    j, skipped = i, 0
    while j < n and skipped < 5 and toks[j]["low"] in _FILLERS and not toks[j]["ends"]:
        j += 1
        skipped += 1
    picked = []
    if j < n and toks[j]["low"] in _HONORIFICS and toks[j]["core"][0].isupper():
        picked.append(j)
        j += 1
    while j < n and len(picked) < 4:
        tok = toks[j]
        if _is_name_token(tok):
            picked.append(j)
            j += 1
            if tok["ends"]:
                break
            continue
        # "Maria de la Cruz": particles only count between two names.
        if picked and tok["low"] in _PARTICLES and not tok["ends"]:
            m = j
            while m < n and m - j < 2 and toks[m]["low"] in _PARTICLES and not toks[m]["ends"]:
                m += 1
            if m < n and _is_name_token(toks[m]):
                picked.extend(range(j, m))
                j = m
                continue
        break
    # An honorific alone is not a name ("here with Coach.").
    if picked and all(toks[k]["low"] in _HONORIFICS for k in picked):
        return [], i
    return picked, j


def _read_title(toks: list, j: int) -> tuple:
    """What comes after a name that says what they do: (title, next index)."""
    n = len(toks)
    k = j
    # "Carla Reyes here, the owner of...": one word of place or time first.
    if k < n and toks[k]["low"] in ("here", "today", "tonight"):
        k += 1
    # "Dre, I'm the founder of...", "Amara, who is our director": the few
    # words that lead up to what they do.
    lead = 0
    while (k < n and lead < 5 and not toks[k]["ends"] and toks[k]["low"] in (
            "the", "a", "an", "who's", "who", "is", "our", "my", "i'm", "i", "am",
            "and", "he's", "she's", "they're", "he", "she")):
        k += 1
        lead += 1
    job = ""
    if k < n and toks[k]["low"] in _JOB_WORDS:
        job = toks[k]["core"].capitalize() if not toks[k]["core"].isupper() else toks[k]["core"]
        if toks[k]["low"] == "ceo":
            job = "CEO"
        ended = toks[k]["ends"]
        k += 1
        if ended:
            return job, k
    if k < n and toks[k]["low"] in ("from", "of", "at", "with", "for", "behind"):
        m = k + 1
        if m < n and toks[m]["low"] == "the":
            m += 1
        org = []
        while m < n and len(org) < 5:
            tok = toks[m]
            capital = tok["core"][0].isupper() and tok["low"] not in ("i", "i'm")
            joiner = (tok["low"] in _ORG_JOINERS and org and m + 1 < n
                      and toks[m + 1]["core"][0].isupper())
            if not (capital or joiner):
                break
            org.append(tok["core"])
            m += 1
            if tok["ends"]:
                break
        if org:
            return (f"{job}, {' '.join(org)}" if job else " ".join(org)), m
    return job, k


def _match(toks: list, i: int, phrase: tuple) -> bool:
    if i + len(phrase) > len(toks):
        return False
    for off, want in enumerate(phrase):
        tok = toks[i + off]
        if tok["low"] != want:
            return False
        # A sentence ending inside the phrase breaks it: "Welcome. Monique..."
        if tok["ends"] and off < len(phrase) - 1:
            return False
    return True


def find_introductions(words: list) -> list:
    """Every place the words introduce a person, in order.

    Each: {name, kind: "self"|"other", t, speaker, quote, title, sure}.
    `speaker` is the voice that SAID the introduction, when voices are known.
    """
    toks = _tokens(words)
    hits, i, n = [], 0, len(toks)
    while i < n:
        found = None
        for kind, table in (("other", _OTHER), ("self", _SELF)):
            for phrase in table:
                if not _match(toks, i, phrase):
                    continue
                last = toks[i + len(phrase) - 1]
                if last["ends"]:
                    continue
                picked, nxt = _read_name(toks, i + len(phrase))
                if not picked:
                    continue
                found = (kind, phrase, picked, nxt)
                break
            if found:
                break
        if not found:
            i += 1
            continue
        kind, phrase, picked, nxt = found
        name = " ".join(toks[k]["core"] for k in picked)
        single = len([k for k in picked if toks[k]["low"] not in _HONORIFICS]) == 1
        last = toks[picked[-1]]
        title, after = _read_title(toks, nxt)
        if single and phrase in (("i'm",), ("i", "am"), ("im",)):
            # "I'm Monique." is an introduction. "I'm Newark born" is not,
            # and one bare capital cannot tell them apart -- so it has to be
            # followed by something an introduction is followed by.
            follows = toks[nxt]["low"] if nxt < n else ""
            if not (last["ends"] or title or follows in ("and", "from", "with", "your")):
                i += 1
                continue
        if single and phrase in (("we", "have"), ("we", "got"), ("i", "have"), ("i", "got"),
                                 ("we've", "got"), ("i've", "got"), ("welcome",),
                                 ("call", "me"), ("introduce",), ("introducing",)):
            # "We got Newark in the building" is not a guest.
            follows = toks[nxt]["low"] if nxt < n else ""
            if not (last["ends"] or title or follows in ("with", "here", "joining", "today")):
                i += 1
                continue
        # A couple of words of lead-in, but never reaching back past a pause.
        quote_from = i
        while quote_from > max(0, i - 2) and toks[quote_from - 1]["raw"][-1:] not in ",.?!;:":
            quote_from -= 1
        # Up to the name, or on through what they do when that was read too.
        quote = " ".join(t["raw"] for t in toks[quote_from:(after if title else nxt)]).strip(" ,;:")
        hits.append({
            "name": name, "kind": kind, "t": round(toks[picked[0]]["start"], 2),
            "speaker": toks[i]["speaker"], "quote": quote[:160], "title": title[:60],
            "sure": True,
        })
        i = max(nxt, i + 1)
    return hits


# ---- a model's help, kept only where the words back it up -------------------

def model_prompt(transcript: str) -> str:
    return (
        "Below is the transcript of one video. List the people who are IN the "
        "video -- speaking, or being spoken with -- and are named in it. Do "
        "not list people who are only talked about, and do not guess a name "
        "that is not said.\n"
        "Reply as JSON only:\n"
        '{"people": [{"name": "exactly as written in the transcript",\n'
        '             "role": "host" | "guest" | "subject",\n'
        '             "title": "what they do, in words from the transcript, or \\"\\"",\n'
        '             "quote": "the few words where they are named"}]}\n'
        "host = the person running the video or asking the questions. "
        "guest = the person being interviewed. subject = the only person "
        "speaking. An empty list is the right answer when nobody is named.\n\n"
        f"TRANSCRIPT:\n{transcript}"
    )


def normalize_model_people(raw, words: list) -> list:
    """A model's list, minus anything the transcript does not contain."""
    people = (raw or {}).get("people") if isinstance(raw, dict) else None
    if not isinstance(people, list):
        return []
    toks = _tokens(words)
    lows = [t["low"] for t in toks]
    said = set(lows)
    out, seen = [], set()
    for p in people[:8]:
        if not isinstance(p, dict):
            continue
        name = " ".join(str(p.get("name") or "").split())[:60]
        parts = [x.strip(_EDGE + _END).lower() for x in name.split()]
        parts = [x for x in parts if x]
        if not parts or len(parts) > 4 or name.lower() in seen:
            continue
        # Every part of the name has to have been said, in that order.
        at = None
        for i in range(len(lows) - len(parts) + 1):
            if lows[i:i + len(parts)] == parts:
                at = i
                break
        if at is None:
            continue
        if all(x in _NOT_NAMES or x in _FILLERS for x in parts):
            continue
        role = str(p.get("role") or "").strip().lower()
        title = " ".join(str(p.get("title") or "").split())[:60]
        if title and not all(w.strip(_EDGE + _END).lower() in said
                             for w in title.split() if len(w.strip(_EDGE + _END)) > 3):
            title = ""
        seen.add(name.lower())
        out.append({
            "name": " ".join(t["core"] for t in toks[at:at + len(parts)]),
            "role": role if role in ROLES else "",
            "title": title, "t": round(toks[at]["start"], 2),
            "speaker": "", "quote": " ".join(str(p.get("quote") or "").split())[:160],
        })
    return out


# ---- putting it together -----------------------------------------------------

def voices(words: list) -> list:
    """The voices that count as people, most talkative first. [] if unanalysed."""
    counts: dict = {}
    for w in words or []:
        if isinstance(w, dict):
            spk = str(w.get("speaker") or "").strip()
            if spk:
                counts[spk] = counts.get(spk, 0) + 1
    total = sum(counts.values())
    if not total:
        return []
    keep = [s for s, c in counts.items() if c / total >= MIN_VOICE_SHARE]
    return sorted(keep or [max(counts, key=counts.get)], key=lambda s: -counts[s])


def _key(name: str) -> str:
    parts = [p for p in name.lower().split() if p not in _HONORIFICS]
    return (parts or name.lower().split() or [""])[0]


def _next_voice_after(toks: list, t: float, not_speaker: str, allowed: list) -> str:
    run_spk, run_n = "", 0
    for tok in toks:
        if tok["start"] < t:
            continue
        if tok["start"] > t + REPLY_WITHIN_S:
            break
        spk = tok["speaker"]
        if not spk or spk == not_speaker or spk not in allowed:
            run_spk, run_n = "", 0
            continue
        run_n = run_n + 1 if spk == run_spk else 1
        run_spk = spk
        if run_n >= REPLY_MIN_WORDS:
            return spk
    return ""


def build(words: list, *, brief: dict | None = None, model_people: list | None = None,
          main_name: str = "") -> dict:
    """Who is in the video, from everything that is known.

    `main_name` is what a person typed for "Who is this?". It wins over
    anything found, because they know and this only reads.
    """
    toks = _tokens(words)
    heard = voices(words)
    intros = find_introductions(words)

    people: dict = {}

    def add(name, **kw):
        k = _key(name)
        cur = people.get(k)
        if cur is None:
            cur = people[k] = {"name": name, "role": "", "title": "", "speaker": "",
                               "said_at": None, "quote": "", "source": "", "sure": False}
        # "Monique" then "Monique Kai": the fuller one is what goes on screen.
        if len(name) > len(cur["name"]):
            cur["name"] = name
        for field, val in kw.items():
            if val in ("", None):
                continue
            if field == "sure":
                cur["sure"] = cur["sure"] or bool(val)
            elif field == "said_at":
                cur["said_at"] = val if cur["said_at"] is None else min(cur["said_at"], val)
            elif not cur[field]:
                cur[field] = val
        return cur

    host_speaker = ""
    for h in intros:
        if h["kind"] == "self":
            add(h["name"], title=h["title"], speaker=h["speaker"], said_at=h["t"],
                quote=h["quote"], source="transcript", sure=h["sure"])
        else:
            p = add(h["name"], role="guest", title=h["title"], said_at=h["t"],
                    quote=h["quote"], source="transcript", sure=h["sure"])
            if h["speaker"]:
                host_speaker = host_speaker or h["speaker"]
                if not p["speaker"]:
                    taken = {q["speaker"] for q in people.values() if q["speaker"]}
                    free = [v for v in heard if v != h["speaker"] and v not in taken]
                    if len(free) == 1:
                        p["speaker"] = free[0]
                    elif len(free) > 1:
                        p["speaker"] = _next_voice_after(toks, h["t"], h["speaker"], free)

    # Whoever introduces a guest is the host, named or not.
    for p in people.values():
        if host_speaker and p["speaker"] == host_speaker and not p["role"]:
            p["role"] = "host"

    used_model = False
    for m in model_people or []:
        used_model = True
        k = _key(m["name"])
        known = k in people
        p = add(m["name"], role=m.get("role"), title=m.get("title"), said_at=m.get("t"),
                quote=m.get("quote"), source="" if known else "model")
        if not known:
            # The rules did not see an introduction, so this rests on the
            # model's reading alone. Shown, but flagged as less certain.
            p["sure"] = False

    # One person talking who says their own name is the subject.
    for p in people.values():
        if not p["role"] and len(people) == 1 and len(heard) <= 1:
            p["role"] = "subject"

    out_people = sorted(people.values(), key=lambda p: (p["said_at"] is None, p["said_at"] or 0))
    for p in out_people:
        p["first_speaks_at"] = None
        if p["speaker"]:
            for tok in toks:
                if tok["speaker"] == p["speaker"]:
                    p["first_speaks_at"] = round(tok["start"], 2)
                    break
        p["source"] = p["source"] or "transcript"

    typed = " ".join(str(main_name or "").split())[:60]
    featured = ""
    if typed:
        featured = typed
    else:
        for want in ("guest", "subject", "host", ""):
            pick = next((p for p in out_people if p["role"] == want and p["sure"]), None) \
                or next((p for p in out_people if p["role"] == want), None)
            if pick:
                featured = pick["name"]
                break

    seen = None
    b = brief if isinstance(brief, dict) else None
    if b is not None and isinstance(b.get("people"), list):
        seen = sum(1 for p in b["people"]
                   if isinstance(p, dict) and p.get("role_guess") != "bystander")
    n_heard = len(heard) or None
    known = [c for c in (seen, n_heard) if c is not None]
    best = max(known) if known else (len(out_people) or None)
    if best is not None:
        best = max(best, len(out_people))
    note = ""
    if seen is not None and n_heard is not None and seen != n_heard:
        if n_heard > seen:
            note = (f"{n_heard} voices are heard but {seen} "
                    f"{'person is' if seen == 1 else 'people are'} on screen in the "
                    "sampled frames, so someone may be off camera.")
        else:
            note = (f"{seen} people are on screen but only {n_heard} "
                    f"{'voice is' if n_heard == 1 else 'voices are'} heard, so "
                    "someone there does not speak.")

    return {
        "version": VERSION,
        "people": out_people,
        "featured": featured,
        "typed": typed,
        "speaker_names": {p["speaker"]: p["name"] for p in out_people
                          if p["speaker"] and p["sure"]},
        "host_speaker": host_speaker,
        "count": {"seen": seen, "heard": n_heard, "named": len(out_people),
                  "best": best, "note": note},
        "used_model": used_model,
    }


def describe(cast: dict | None) -> str:
    """One line for a person to read: "Monique Kai (guest), Dre (host)"."""
    c = cast if isinstance(cast, dict) else {}
    bits = []
    for p in c.get("people") or []:
        extra = [x for x in (p.get("role"), p.get("title")) if x]
        bits.append(p["name"] + (f" ({', '.join(extra)})" if extra else ""))
    return ", ".join(bits)


def as_prompt_text(cast: dict | None) -> str:
    """A short block another model call can read. '' when nobody is named."""
    c = cast if isinstance(cast, dict) else {}
    people = c.get("people") or []
    typed = c.get("typed") or ""
    if not people and not typed:
        return ""
    lines = ["PEOPLE IN THIS VIDEO (names as said in it; use these exact "
             "spellings for any name put on screen):"]
    if typed:
        lines.append(f"  {typed} — named by the editor as the person this clip features")
    for p in people:
        if typed and _key(p["name"]) == _key(typed):
            continue
        bits = [x for x in (p.get("role"), p.get("title")) if x]
        at = p.get("said_at")
        when = f"named at [{int(at // 60):02d}:{int(at % 60):02d}]" if at is not None else ""
        tail = "; ".join(x for x in (", ".join(bits), when) if x)
        lines.append(f"  {p['name']}" + (f" — {tail}" if tail else "")
                     + ("" if p.get("sure") else " (less certain)"))
    return "\n".join(lines)
