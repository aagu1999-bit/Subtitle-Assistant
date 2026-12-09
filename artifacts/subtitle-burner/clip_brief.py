"""The clip brief: what is actually on screen, from a handful of frames.

Every planning step in this app reads the transcript and nothing else. The
hook is chosen without knowing whether the speaker is even in shot; a
graphic is placed without knowing where the face is; an "interview" is
planned without knowing there are two people. Vision existed only as a
five-frame check on the finished export, answering {"issues": [...]}.

This is the missing input, and it is deliberately cheap:

  - A FEW frames, never the whole video: the opening, the end, and the
    middle of the longest shots. One model call per clip, once, cached.
  - One broad answer that many tools can read, instead of each tool asking
    its own narrow question of its own frames.

What the model returns is model output that other tools will act on, so it
goes through `normalize` exactly as look content goes through its gate:
unknown keys are dropped, enumerations are held to their allowed values,
strings and lists are capped, and a frame time the model made up is thrown
away. Things a model is bad at are not asked of it -- face boxes come from
the local detector and are merged in by the caller, never guessed.

No Flask, no HTTP, no ffmpeg in here: frame times in, a prompt out, a raw
dict in, a checked dict out.
"""
from __future__ import annotations

VERSION = 1
MAX_FRAMES = 8
MIN_GAP_S = 0.75          # two frames closer than this show the same thing

FORMATS = ("talking_head", "interview", "podcast", "panel", "screen_recording",
           "tutorial", "product_demo", "vlog", "event", "voiceover_broll", "other")
SHOTS = ("close", "medium", "wide", "screen", "broll", "graphic", "other")
ANGLES = ("eye_level", "high", "low")
MOVEMENT = ("static", "handheld", "moving")
ORIENTATIONS = ("vertical", "horizontal", "square")
LIGHTING = ("soft", "bright", "low", "harsh", "mixed")
LEVELS = ("low", "medium", "high")
POSITIONS = ("left", "center", "right")
ROLES = ("host", "guest", "subject", "bystander", "unknown")
VARIETY = ("single_setup", "few_setups", "many_setups")
MOODS = ("warm", "cool", "neutral")
BRIGHTNESS = ("dark", "mid", "bright")
TEXT_KINDS = ("caption", "title", "slide", "sign", "ui", "logo", "watermark", "other")
# A 3x3 grid, named so a person can read it. Used for "where is there room".
CELLS = ("top_left", "top", "top_right", "left", "center", "right",
         "bottom_left", "bottom", "bottom_right")
GRAPHICS = ("burned_captions", "lower_third", "watermark", "letterbox",
            "picture_in_picture", "split_screen")


# ---- who is in the conversation ---------------------------------------------

def people_in_conversation(brief: dict | None) -> int | None:
    """How many of the people seen are part of the talking, or None.

    Not everyone in the picture is in the conversation. A crowd in a
    cutaway and a passer-by behind the guest are people the model lists
    (it is asked for everyone it sees) and none of them will ever own a
    voice. Counted here: anyone not marked a bystander who appears in at
    least one frame that is not b-roll -- or in no frame at all, when the
    model named them without placing them, since that is no evidence
    against.

    None when nothing has looked, or nobody is on screen: a voice-over has
    no faces and any number of voices, so an empty picture says nothing.
    """
    if not isinstance(brief, dict):
        return None
    people = brief.get("people")
    if not isinstance(people, list) or not people:
        return None
    frames = [f for f in (brief.get("frames") or []) if isinstance(f, dict)]
    placed, in_shot = set(), set()
    for f in frames:
        ids = [str(x) for x in (f.get("people") or [])]
        placed.update(ids)
        if f.get("shot") != "broll":
            in_shot.update(ids)
    n = 0
    for p in people:
        if not isinstance(p, dict) or p.get("role_guess") == "bystander":
            continue
        pid = str(p.get("id") or "")
        if pid in placed and pid not in in_shot:
            continue                     # only ever seen in a cutaway
        n += 1
    return n or None


# ---- which frames -----------------------------------------------------------

def frame_times(duration: float, cuts: list | None = None,
                n: int = MAX_FRAMES) -> list[float]:
    """A few moments worth looking at, in time order.

    The opening and the end are always in -- the first is what a hook would
    be judged against and the last is where an outro lives. The rest are the
    MIDDLES of the longest shots, because a frame on a cut is a blur of two
    pictures, and the long shots are where the clip spends its time.
    """
    d = max(0.0, float(duration or 0))
    if d <= 0:
        return []
    n = max(1, min(MAX_FRAMES, int(n)))
    edge = min(0.5, d / 4)
    picks = [edge, d - edge] if d - 2 * edge >= MIN_GAP_S else [d / 2]
    bounds = [0.0] + sorted(float(c) for c in (cuts or []) if 0 < float(c) < d) + [d]
    shots = sorted(((b - a, (a + b) / 2) for a, b in zip(bounds, bounds[1:])),
                   reverse=True)
    # No cuts means one shot: spread evenly through it instead.
    if len(shots) == 1:
        shots = [(0.0, d * (i + 0.5) / n) for i in range(n)]
    for _len, mid in shots:
        if len(picks) >= n:
            break
        if all(abs(mid - p) >= MIN_GAP_S for p in picks):
            picks.append(mid)
    return sorted(round(p, 2) for p in picks)


# ---- what to ask ------------------------------------------------------------

def build_prompt(times: list[float], *, duration: float = 0.0,
                 transcript_excerpt: str = "") -> str:
    def opts(values):
        return "|".join(values)

    lines = [
        "You are the assistant editor logging a clip before the edit starts. "
        "Each image is one frame of the SAME source video, labelled with its time. "
        f"There are {len(times)} frames from a {float(duration):.0f}s clip; they are a "
        "sample, not the whole thing.",
        "",
        "Describe only what you can SEE. Do not guess a person's name, age, "
        "ethnicity or identity. If something is not visible, leave it out or "
        "use an empty list -- an honest gap is more useful than a guess.",
        "",
        "Reply as ONE JSON object with exactly these keys:",
        "{",
        '  "summary": two sentences: what kind of clip this is and what is in it,',
        f'  "format": {opts(FORMATS)},',
        f'  "visual_variety": {opts(VARIETY)},',
        '  "setting": {"place": short phrase e.g. "home office", "indoor": true|false,',
        f'              "lighting": {opts(LIGHTING)}, "background": short phrase,',
        '              "background_busy": true|false},',
        f'  "camera": {{"framing": {opts(SHOTS[:3])}, "angle": {opts(ANGLES)},',
        f'             "movement": {opts(MOVEMENT)}, "orientation": {opts(ORIENTATIONS)},',
        '             "issues": [short phrases, e.g. "soft focus", "head cut off"]},',
        '  "people": [one per distinct person seen, most on-screen first:',
        '     {"id": "A", "look": how to tell them apart, clothing and hair only,',
        f'      "position": {opts(POSITIONS)}, "role_guess": {opts(ROLES)},',
        f'      "looks_at_camera": true|false, "energy": {opts(LEVELS)},',
        '      "gestures": true|false, "holding": [things in their hands]}],',
        '  "objects": [things physically in shot that could be pointed at],',
        '  "screen_content": {"present": true|false, "what": e.g. "slides", "code editor"},',
        '  "on_screen_text": [{"text": the words exactly, '
        f'"kind": {opts(TEXT_KINDS)}, "where": one grid cell}}],',
        f'  "existing_graphics": [any of {opts(GRAPHICS)} already burned into the picture],',
        '  "brands_visible": [logos or product names that can be read],',
        f'  "palette": {{"colors": [up to 4 hex colours that dominate], "mood": {opts(MOODS)},',
        f'              "brightness": {opts(BRIGHTNESS)}}},',
        f'  "energy": {opts(LEVELS)},',
        '  "free_space": [grid cells that stay clear of faces and text in EVERY frame],',
        '  "cautions": [things an editor should know before publishing, e.g. '
        '"a child is visible", "a phone number is readable", "another brand\'s logo"],',
        '  "frames": [one per image, in order:',
        '     {"t": the frame\'s time in seconds, '
        f'"shot": {opts(SHOTS)},',
        '      "what": one sentence on what is happening,',
        '      "people": [ids visible], "speaking": id of whoever\'s mouth is open, or null,',
        '      "faces_in": [grid cells with a face], "text_in": [grid cells with text],',
        '      "eyes_open": true|false|null, "sharp": true|false,',
        '      "strong_still": true if this frame would work as an opening image]}',
        "}",
        "",
        "The grid cells are: " + ", ".join(CELLS) + ".",
    ]
    if transcript_excerpt.strip():
        lines += ["", "For context only, the clip opens with these words "
                      "(do not describe them, describe the picture):",
                  transcript_excerpt.strip()[:600]]
    return "\n".join(lines)


# ---- the gate ---------------------------------------------------------------

def _text(v, cap: int) -> str:
    if v is None or isinstance(v, (dict, list, bool)):
        return ""
    return " ".join(str(v).split())[:cap]


def _enum(v, allowed, default=None):
    s = _text(v, 40).lower().replace(" ", "_").replace("-", "_")
    return s if s in allowed else default


def _flag(v):
    return v if isinstance(v, bool) else None


def _texts(v, cap: int, limit: int) -> list[str]:
    out = []
    for item in v if isinstance(v, list) else []:
        s = _text(item, cap)
        if s and s not in out:
            out.append(s)
        if len(out) >= limit:
            break
    return out


def _enums(v, allowed, limit: int | None = None) -> list[str]:
    out = []
    for item in v if isinstance(v, list) else []:
        s = _enum(item, allowed)
        if s and s not in out:
            out.append(s)
    return out[:limit] if limit else out


def _put(out: dict, key: str, val) -> None:
    """Keep a value only when there is one. Absent beats a placeholder."""
    if val is None or val == "" or val == [] or val == {}:
        return
    out[key] = val


def _hex(v) -> str:
    s = _text(v, 9).lstrip("#")
    if len(s) == 6 and all(c in "0123456789abcdefABCDEF" for c in s):
        return "#" + s.upper()
    return ""


def normalize(raw, times: list[float]) -> dict:
    """The model's answer, reduced to what other tools may rely on."""
    raw = raw if isinstance(raw, dict) else {}
    out: dict = {"version": VERSION}
    _put(out, "summary", _text(raw.get("summary"), 400))
    _put(out, "format", _enum(raw.get("format"), FORMATS))
    _put(out, "visual_variety", _enum(raw.get("visual_variety"), VARIETY))
    _put(out, "energy", _enum(raw.get("energy"), LEVELS))

    s = raw.get("setting") if isinstance(raw.get("setting"), dict) else {}
    setting: dict = {}
    _put(setting, "place", _text(s.get("place"), 60))
    _put(setting, "indoor", _flag(s.get("indoor")))
    _put(setting, "lighting", _enum(s.get("lighting"), LIGHTING))
    _put(setting, "background", _text(s.get("background"), 120))
    _put(setting, "background_busy", _flag(s.get("background_busy")))
    _put(out, "setting", setting)

    c = raw.get("camera") if isinstance(raw.get("camera"), dict) else {}
    camera: dict = {}
    _put(camera, "framing", _enum(c.get("framing"), SHOTS[:3]))
    _put(camera, "angle", _enum(c.get("angle"), ANGLES))
    _put(camera, "movement", _enum(c.get("movement"), MOVEMENT))
    _put(camera, "orientation", _enum(c.get("orientation"), ORIENTATIONS))
    _put(camera, "issues", _texts(c.get("issues"), 60, 6))
    _put(out, "camera", camera)

    people, ids = [], []
    for i, p in enumerate(raw.get("people") if isinstance(raw.get("people"), list) else []):
        if not isinstance(p, dict) or len(people) >= 6:
            continue
        pid = _text(p.get("id"), 4).upper() or chr(ord("A") + i)
        if pid in ids:
            continue
        person: dict = {"id": pid}
        _put(person, "look", _text(p.get("look"), 120))
        _put(person, "position", _enum(p.get("position"), POSITIONS))
        _put(person, "role_guess", _enum(p.get("role_guess"), ROLES))
        _put(person, "looks_at_camera", _flag(p.get("looks_at_camera")))
        _put(person, "energy", _enum(p.get("energy"), LEVELS))
        _put(person, "gestures", _flag(p.get("gestures")))
        _put(person, "holding", _texts(p.get("holding"), 40, 4))
        people.append(person)
        ids.append(pid)
    out["people"] = people          # [] is information: nobody is on screen

    _put(out, "objects", _texts(raw.get("objects"), 40, 12))
    sc = raw.get("screen_content") if isinstance(raw.get("screen_content"), dict) else {}
    if _flag(sc.get("present")):
        out["screen_content"] = {"present": True}
        _put(out["screen_content"], "what", _text(sc.get("what"), 80))

    texts = []
    for item in raw.get("on_screen_text") if isinstance(raw.get("on_screen_text"), list) else []:
        if not isinstance(item, dict) or len(texts) >= 10:
            continue
        words = _text(item.get("text"), 160)
        if not words:
            continue
        row = {"text": words}
        _put(row, "kind", _enum(item.get("kind"), TEXT_KINDS))
        _put(row, "where", _enum(item.get("where"), CELLS))
        texts.append(row)
    _put(out, "on_screen_text", texts)
    _put(out, "existing_graphics", _enums(raw.get("existing_graphics"), GRAPHICS))
    _put(out, "brands_visible", _texts(raw.get("brands_visible"), 40, 8))

    pal = raw.get("palette") if isinstance(raw.get("palette"), dict) else {}
    palette: dict = {}
    _put(palette, "colors", [h for h in (_hex(x) for x in
                                         (pal.get("colors") if isinstance(pal.get("colors"), list) else []))
                             if h][:4])
    _put(palette, "mood", _enum(pal.get("mood"), MOODS))
    _put(palette, "brightness", _enum(pal.get("brightness"), BRIGHTNESS))
    _put(out, "palette", palette)

    _put(out, "cautions", _texts(raw.get("cautions"), 120, 6))

    # Frames: only ones that are really frames we sent. A time the model
    # invented would send another tool to a moment nobody looked at.
    frames, used = [], set()
    for f in raw.get("frames") if isinstance(raw.get("frames"), list) else []:
        if not isinstance(f, dict):
            continue
        try:
            t = float(f.get("t"))
        except (TypeError, ValueError):
            continue
        near = min(times, key=lambda x: abs(x - t), default=None)
        if near is None or abs(near - t) > 0.6 or near in used:
            continue
        used.add(near)
        row = {"t": near}
        _put(row, "shot", _enum(f.get("shot"), SHOTS))
        _put(row, "what", _text(f.get("what"), 200))
        _put(row, "people", [x for x in (_text(v, 4).upper() for v in
                                         (f.get("people") if isinstance(f.get("people"), list) else []))
                             if x in ids])
        speaking = _text(f.get("speaking"), 4).upper()
        _put(row, "speaking", speaking if speaking in ids else None)
        _put(row, "faces_in", _enums(f.get("faces_in"), CELLS))
        _put(row, "text_in", _enums(f.get("text_in"), CELLS))
        _put(row, "eyes_open", _flag(f.get("eyes_open")))
        _put(row, "sharp", _flag(f.get("sharp")))
        _put(row, "strong_still", _flag(f.get("strong_still")))
        frames.append(row)
    frames.sort(key=lambda r: r["t"])
    out["frames"] = frames
    out["frames_sampled"] = len(times)

    # Free space is only trusted where no frame contradicts it: a cell the
    # model called free but also reported a face or text in is not free.
    taken = {cell for fr in frames for cell in fr.get("faces_in", []) + fr.get("text_in", [])}
    _put(out, "free_space", [c for c in _enums(raw.get("free_space"), CELLS) if c not in taken])
    return out


# ---- faces, from the detector rather than the model -------------------------

def cells_of_box(box: dict) -> list[str]:
    """The grid cells a normalised box {x0,y0,x1,y1} touches."""
    try:
        x0, y0 = max(0.0, float(box["x0"])), max(0.0, float(box["y0"]))
        x1, y1 = min(1.0, float(box["x1"])), min(1.0, float(box["y1"]))
    except (KeyError, TypeError, ValueError):
        return []
    out = []
    for row in range(3):
        for col in range(3):
            if x0 < (col + 1) / 3 and x1 > col / 3 and y0 < (row + 1) / 3 and y1 > row / 3:
                out.append(CELLS[row * 3 + col])
    return out


def merge_faces(brief: dict, boxes_by_time: dict) -> dict:
    """Add measured face boxes, and let them overrule the model's free space.

    `boxes_by_time` is {frame time: [{x0,y0,x1,y1}, ...]} from a local face
    detector. Where it found a face, that cell is not free whatever the
    model said. Where no detector ran, the brief is returned unchanged and
    says so, so a reader knows the free space is the model's word alone.
    """
    out = dict(brief)
    if not boxes_by_time:
        out["faces_measured"] = False
        return out
    taken: set[str] = set()
    frames = []
    for fr in out.get("frames", []):
        row = dict(fr)
        boxes = boxes_by_time.get(fr["t"])
        if boxes is not None:
            row["face_boxes"] = [{k: round(float(b[k]), 3) for k in ("x0", "y0", "x1", "y1")}
                                 for b in boxes][:6]
            for b in row["face_boxes"]:
                taken.update(cells_of_box(b))
        frames.append(row)
    out["frames"] = frames
    out["faces_measured"] = True
    if "free_space" in out:
        out["free_space"] = [c for c in out["free_space"] if c not in taken]
        if not out["free_space"]:
            out.pop("free_space")
    return out


# ---- for other tools' prompts -----------------------------------------------

def as_prompt_text(brief: dict | None, *, span: tuple[float, float] | None = None,
                   shift: float = 0.0) -> str:
    """A short block another model call can read. '' when there is no brief.

    The brief's frame times are on the SOURCE clip's clock. A reader working
    on a piece of that clip passes `span` (the piece, in source seconds) so
    only frames inside it are listed, and `shift` (where the piece starts)
    so the listed times are on the same clock as its transcript. What is
    true of the whole clip -- who is in it, where it is -- is kept either way.
    """
    b = brief if isinstance(brief, dict) else {}
    if not b.get("frames"):
        return ""
    lines = [f"WHAT IS ON SCREEN (from {b.get('frames_sampled', len(b['frames']))} "
             "sampled frames, not the whole video):"]
    if b.get("summary"):
        lines.append(f"  {b['summary']}")
    head = [f"format {b['format']}" if b.get("format") else "",
            f"energy {b['energy']}" if b.get("energy") else "",
            (b.get("setting") or {}).get("place", ""),
            f"{(b.get('camera') or {}).get('framing', '')} shot".strip() if (b.get("camera") or {}).get("framing") else ""]
    head = [h for h in head if h]
    if head:
        lines.append("  " + "; ".join(head))
    people = b.get("people") or []
    if people:
        lines.append("  people: " + "; ".join(
            f"{p['id']} ({', '.join(x for x in (p.get('look', ''), p.get('position', ''), p.get('role_guess', '')) if x)})"
            for p in people))
    else:
        lines.append("  people: nobody is on screen in the sampled frames")
    if b.get("objects"):
        lines.append("  in shot: " + ", ".join(b["objects"][:8]))
    if (b.get("screen_content") or {}).get("present"):
        lines.append("  a screen is shown: " + (b["screen_content"].get("what") or "content"))
    if b.get("on_screen_text"):
        lines.append("  text already on screen: " + "; ".join(
            f"“{t['text'][:60]}”" for t in b["on_screen_text"][:4]))
    if b.get("existing_graphics"):
        lines.append("  already burned in: " + ", ".join(g.replace("_", " ") for g in b["existing_graphics"]))
    if b.get("free_space"):
        lines.append("  room for a graphic: " + ", ".join(c.replace("_", " ") for c in b["free_space"]))
    if b.get("cautions"):
        lines.append("  cautions: " + "; ".join(b["cautions"][:3]))
    for fr in b["frames"]:
        if span and not (span[0] <= fr["t"] <= span[1]):
            continue
        at = max(0.0, fr["t"] - shift)
        bits = [fr.get("shot", ""), fr.get("what", "")]
        if fr.get("strong_still"):
            bits.append("strong opening image")
        if fr.get("eyes_open") is False:
            bits.append("eyes closed")
        if fr.get("sharp") is False:
            bits.append("blurry")
        lines.append(f"  [{int(at // 60):02d}:{int(at % 60):02d}] " + " — ".join(x for x in bits if x))
    return "\n".join(lines)
