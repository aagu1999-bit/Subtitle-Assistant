"""How each kind of video is edited: its pace, its look, and when a graphic belongs.

One profile per path a video can take (Interviews, To camera, Short clips,
Session, Recap, Compilation). A profile is the place a person refines "this
is how my interviews are cut" once, instead of setting it up again on every
video. It carries three things:

  cadence   how often something happens, and how much silence is left in
  branding  which caption look and which name plate this kind of video wears
  graphics  a table of cues: what has to be said or seen for a graphic to
            earn its place

Pure rules, no model and no files. The app stores what a person changed and
hands it to `resolve`; everything else here is arithmetic on a profile.
"""
from __future__ import annotations

VERSION = 1

# How much happens. A multiplier on the number of moves and graphics the
# editor would otherwise place, on top of the per-edit intensity dial.
PACES = {"calm": 0.6, "steady": 1.0, "lively": 1.4}
PACE_WORDS = {
    "calm": "Calm — few moves, room to breathe",
    "steady": "Steady — a move when the point lands",
    "lively": "Lively — something every few seconds",
}

# Who gets a name plate.
PLATE_WHO = {
    "everyone": "Everyone who is named",
    "guests": "Guests only, not the host",
    "main": "Only the main person",
}

DEFAULT_PLATE_LOOK = "name lower third"
PLATE_SECONDS = 4.0
# Two plates closer together than this read as one flickering.
PLATE_GAP = 5.0

# The cue table. `when` is the sentence a person reads and an AI follows;
# `treatments` are the planner's own names for what the rule switches on.
RULES = {
    "name_plate": {
        "name": "Name plate",
        "when": "The first time a named person speaks.",
        "treatments": ("look:lower-third",),
    },
    "punch_in": {
        "name": "Lean in",
        "when": "On the opening line, and on the sentence that carries the point.",
        "treatments": ("punch", "clean_zoom"),
    },
    "big_word": {
        "name": "Big words on screen",
        "when": "A short phrase, said with conviction, that sums up the point.",
        "treatments": ("look:backdrop-word", "look:huge-strike", "look:kinetic-slam",
                       "kinetic_text", "device:kinetic_text"),
    },
    "number": {
        "name": "Number",
        "when": "A number, price or percentage is said out loud.",
        "treatments": ("look:number-counter", "device:counter"),
    },
    "list": {
        "name": "List or steps",
        "when": "Three or more steps or items are named in a row.",
        "treatments": ("look:todo", "device:step_tracker"),
    },
    "compare": {
        "name": "Side by side",
        "when": "Two things are compared, or a before and an after.",
        "treatments": ("device:venn", "device:node_map", "device:timeline_scrubber",
                       "device:toggle_meter", "look:screenshot-tour"),
    },
    "phone": {
        "name": "Phone and social",
        "when": "A message, a search or a notification is mentioned, or people are asked to follow.",
        "treatments": ("device:chat_bubbles", "device:notification", "device:search_bar",
                       "device:subscribe_button"),
    },
    "broll": {
        "name": "Cutaway picture",
        "when": "A story about a place or a thing that is not on screen.",
        "treatments": ("broll",),
    },
    "stamp": {
        "name": "Stamp",
        "when": "A punchline, or a flat no.",
        "treatments": ("look:reject-stamp",),
    },
}
RULE_ORDER = ("name_plate", "punch_in", "big_word", "number", "list", "compare",
              "phone", "broll", "stamp")

# `format` is the planner's motion system for this kind of video, or None to
# let the words decide graphic by graphic.
DEFAULTS = {
    "interviews": {
        "label": "Interview",
        "phrase": "interviews",
        "format": "interview",
        "pace": "steady",
        "pause_keep_s": 1.0,
        "graphics_per_min": 2.0,
        "caption_look": "",
        "plate_who": "everyone",
        "plate_look": DEFAULT_PLATE_LOOK,
        "rules_on": ("name_plate", "punch_in", "big_word"),
        "notes": (
            "Stay with the person answering. Lean in on answers, never on questions.",
            "Leave a beat after a strong answer before the next thing happens.",
        ),
    },
    "tocamera": {
        "label": "To camera",
        "phrase": "to-camera videos",
        "format": None,
        "pace": "lively",
        "pause_keep_s": 0.6,
        "graphics_per_min": 4.0,
        "caption_look": "",
        "plate_who": "main",
        "plate_look": DEFAULT_PLATE_LOOK,
        "rules_on": ("name_plate", "punch_in", "big_word", "number", "list", "compare",
                     "phone", "broll"),
        "notes": (
            "One person carries it, so the picture has to keep changing: a move or a "
            "graphic whenever a new idea starts.",
        ),
    },
    "shorts": {
        "label": "Short clips",
        "phrase": "short clips",
        "format": None,
        "pace": "lively",
        "pause_keep_s": 0.45,
        "graphics_per_min": 5.0,
        "caption_look": "",
        "plate_who": "main",
        "plate_look": DEFAULT_PLATE_LOOK,
        "rules_on": ("name_plate", "punch_in", "big_word", "number", "phone"),
        "notes": (
            "The first two seconds decide it: open on the strongest line with a lean in.",
            "No dead air. Every graphic is short and gone before the next sentence.",
        ),
    },
    "session": {
        "label": "Session",
        "phrase": "sessions",
        "format": None,
        "pace": "calm",
        "pause_keep_s": 0.9,
        "graphics_per_min": 1.5,
        "caption_look": "",
        "plate_who": "main",
        "plate_look": DEFAULT_PLATE_LOOK,
        "rules_on": ("name_plate", "punch_in", "number", "list"),
        "notes": (
            "A long sitting. Let it run; mark the start of each new topic and little else.",
        ),
    },
    "recap": {
        "label": "Recap",
        "phrase": "recaps",
        "format": "event_recap",
        "pace": "lively",
        "pause_keep_s": 0.6,
        "graphics_per_min": 3.0,
        "caption_look": "",
        "plate_who": "everyone",
        "plate_look": DEFAULT_PLATE_LOOK,
        "rules_on": ("punch_in", "big_word", "number", "list", "compare"),
        "notes": (
            "The footage is the story. Words on screen name the moment; they do not explain it.",
        ),
    },
    "compilation": {
        "label": "Compilation",
        "phrase": "compilations",
        "format": None,
        "pace": "steady",
        "pause_keep_s": 0.7,
        "graphics_per_min": 2.0,
        "caption_look": "",
        "plate_who": "everyone",
        "plate_look": DEFAULT_PLATE_LOOK,
        "rules_on": ("name_plate", "punch_in", "big_word"),
        "notes": (
            "Each clip was already chosen. Name who is speaking and stay out of the way.",
        ),
    },
}
KEYS = tuple(DEFAULTS)

# What a video was found to be, for one nobody has chosen a path for yet.
KIND_TO_KEY = {
    "interview": "interviews",
    "conversation": "interviews",
    "talking_head": "tocamera",
    "screen": "tocamera",
    "voiceover": "recap",
    "footage": "recap",
}


def key_for(chosen_template: str | None, kind: str | None = None) -> str | None:
    """The profile a video is edited under: the path taken, else what it looks like."""
    if chosen_template in DEFAULTS:
        return chosen_template
    return KIND_TO_KEY.get(str(kind or ""))


def clean_changes(raw) -> dict:
    """What a person may change about a profile, and nothing else."""
    out: dict = {}
    if not isinstance(raw, dict):
        return out
    if raw.get("pace") in PACES:
        out["pace"] = raw["pace"]
    if raw.get("plate_who") in PLATE_WHO:
        out["plate_who"] = raw["plate_who"]
    for key, lo, hi in (("pause_keep_s", 0.25, 3.0), ("graphics_per_min", 0.0, 12.0)):
        if raw.get(key) is not None:
            try:
                out[key] = round(max(lo, min(hi, float(raw[key]))), 2)
            except (TypeError, ValueError):
                pass
    for key, cap in (("caption_look", 60), ("plate_look", 80)):
        if isinstance(raw.get(key), str):
            out[key] = raw[key].strip()[:cap]
    if isinstance(raw.get("rules_on"), (list, tuple)):
        out["rules_on"] = [r for r in RULE_ORDER if r in set(map(str, raw["rules_on"]))]
    return out


def resolve(key: str | None, changes: dict | None = None) -> dict | None:
    """The profile for a path, with a person's changes laid over the defaults."""
    if key not in DEFAULTS:
        return None
    base = DEFAULTS[key]
    mine = clean_changes(changes)
    prof = {"version": VERSION, "key": key, **base, **mine}
    prof["rules_on"] = [r for r in RULE_ORDER if r in set(prof["rules_on"])]
    prof["notes"] = list(base["notes"])
    prof["plate_look"] = prof.get("plate_look") or DEFAULT_PLATE_LOOK
    prof["changed"] = sorted(k for k, v in mine.items()
                             if (list(v) if isinstance(v, (list, tuple)) else v)
                             != (list(base[k]) if isinstance(base[k], (list, tuple)) else base[k]))
    return prof


def pace_scale(profile: dict | None) -> float:
    return PACES.get((profile or {}).get("pace"), 1.0)


def allows(profile: dict | None, treatment: str) -> bool:
    """May the planner use this treatment under this profile?

    Something no rule speaks for is always allowed, so a look added to the
    planner later is not silently switched off by an older profile.
    """
    if not profile:
        return True
    on = set(profile.get("rules_on") or ())
    governed = False
    for rule_id, rule in RULES.items():
        if treatment in rule["treatments"]:
            governed = True
            if rule_id in on:
                return True
    return not governed


def rules_for_page(profile: dict) -> list[dict]:
    on = set(profile.get("rules_on") or ())
    return [{"id": r, "name": RULES[r]["name"], "when": RULES[r]["when"], "on": r in on}
            for r in RULE_ORDER]


def for_page(profile: dict) -> dict:
    return {
        "key": profile["key"], "label": profile["label"], "phrase": profile["phrase"],
        "pace": profile["pace"], "pace_words": PACE_WORDS[profile["pace"]],
        "pause_keep_s": profile["pause_keep_s"],
        "graphics_per_min": profile["graphics_per_min"],
        "caption_look": profile.get("caption_look") or "",
        "plate_who": profile["plate_who"], "plate_look": profile["plate_look"],
        "rules": rules_for_page(profile), "notes": list(profile["notes"]),
        "changed": list(profile.get("changed") or []),
    }


def as_prompt_text(profile: dict | None) -> str:
    """The profile as the editor's standing instructions, for a model to follow."""
    if not profile:
        return ""
    lines = [f"HOW THIS KIND OF VIDEO IS EDITED ({profile['label']}):",
             f"- Pace: {PACE_WORDS[profile['pace']].split(' — ')[1]}."]
    lines += [f"- {n}" for n in profile.get("notes") or ()]
    on = set(profile.get("rules_on") or ())
    cues = [f"  - {RULES[r]['name']}: {RULES[r]['when']}"
            for r in RULE_ORDER if r in on and r != "name_plate"]
    if cues:
        lines.append("- What earns a move or a graphic here, and nothing else does:")
        lines += cues
    off = [RULES[r]["name"].lower() for r in RULE_ORDER if r not in on and r != "name_plate"]
    if off:
        lines.append("- Not used in this kind of video: " + ", ".join(off) + ".")
    lines.append("- Name plates are placed separately. Do not add one.")
    return "\n".join(lines)


def _wanted(person: dict, cast: dict, who: str) -> bool:
    if not person.get("sure") or not str(person.get("name") or "").strip():
        return False
    if who == "main":
        return person.get("name") == cast.get("featured")
    if who == "guests":
        return person.get("role") != "host"
    return True


def name_plates(profile: dict | None, cast: dict | None, words: list | None,
                t_in: float, t_out: float) -> list[dict]:
    """Where a name goes on screen in the piece [t_in, t_out] of a clip.

    Source seconds in, source seconds out. A plate goes up when the person
    first speaks inside the piece. When the voices have not been told apart,
    it goes up as their name is said; and for the main person of a piece cut
    from later in the clip, at the top of the piece.
    """
    if not profile or "name_plate" not in set(profile.get("rules_on") or ()):
        return []
    people = [p for p in (cast or {}).get("people") or []
              if _wanted(p, cast or {}, profile.get("plate_who") or "everyone")]
    window = [w for w in words or []
              if t_in <= float(w.get("start", 0) or 0) < t_out]
    out = []
    for p in people:
        at, how = None, ""
        voice = p.get("speaker")
        if voice:
            first = next((w for w in window if w.get("speaker") == voice), None)
            if first is not None:
                at, how = float(first.get("start") or 0), "first speaks"
        if at is None and not voice:
            said = p.get("said_at")
            if said is not None and t_in <= float(said) < t_out:
                at, how = float(said), "name is said"
            elif (said is not None and float(said) < t_in
                  and p.get("name") == (cast or {}).get("featured")):
                at, how = t_in + 0.6, "top of the piece"
        if at is None:
            continue
        at = max(t_in, min(at + 0.3, t_out - 1.5))
        if at < t_in:
            continue
        out.append({"name": str(p["name"])[:40], "title": str(p.get("title") or "")[:48],
                    "role": p.get("role") or "", "at": round(at, 2),
                    "seconds": PLATE_SECONDS, "how": how})
    out.sort(key=lambda x: x["at"])
    spaced: list[dict] = []
    for plate in out:
        if spaced and plate["at"] - spaced[-1]["at"] < PLATE_GAP:
            plate["at"] = round(spaced[-1]["at"] + PLATE_GAP, 2)
            if plate["at"] > t_out - 1.5:
                continue
        spaced.append(plate)
    return spaced
