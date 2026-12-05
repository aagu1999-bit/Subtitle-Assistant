"""Your words in a Hyperframes graphic, instead of the sample's.

Every Hyperframes overlay here came from a registry with its demo content
written into the HTML: the lower thirds say "Dr. Maya Chen, Host ·
Neuroscientist", the follow cards say "HeyGen, 47.5K followers", the post
cards say "Prompt to replace this title". Nothing passed anything in, so
that is what was rendered into people's videos, and there was nothing a
settings panel could have changed.

This module says, per composition, which pieces of text are CONTENT -- as
`fields`, the same shape a Remotion recipe declares, so the same gate
validates them and the same panel draws them -- and where each one lives
in the file. `apply` returns the composition with those places rewritten.

The registry files are not edited. They are vendored (each starts with a
`hyperframes-registry-item` comment) and an edit would be lost on the next
update; a patched copy is rendered instead. The price is that a registry
update can move an element this module points at, so `check` verifies
every target still resolves, and tests/test_hyperframes_slots.py runs it
against the real files.

What is drawn when a field is left out:

  - If NOTHING was given, each field shows its `ghost` -- "Your name",
    "Your role". A graphic nobody has filled in should look unfilled, not
    look like it is about somebody called Maya.
  - If anything was given, a field that was left out is empty. A lower
    third given only a name draws only a name. Counts and dates never have
    a ghost: a made-up follower count is still a made-up follower count.

Pure functions and a table; no Flask, no rendering.
"""
from __future__ import annotations

import hashlib
import html as _html
import json
import re
import urllib.parse

# ---- where things are ---------------------------------------------------------
#
# A patch is a tuple. The first item says how to find the place:
#
#   ("id", "lt-name")            the element with that id: its contents
#   ("cls", "handle", 0)         the nth element carrying that class
#   ("tag", "text", 0)           the nth element of that tag (an svg <text>)
#   ("js", "text")               every `text: "..."` in the page's script
#   ("lit", "BILD EXKLUSIV")     every "BILD EXKLUSIV" string literal
#   ("var", "name")              a composition variable the page already reads
#   ("ticker", "nt-ticker-track") a scrolling row of items (a `lines` field)
#   ("comments",)                 the comment list of yt-comment-card (`rows`)


def _text(max_len: int, ghost: str = "", *patches) -> dict:
    return {"type": "text", "max": max_len, "ghost": ghost, "at": list(patches)}


def _initials(name) -> str:
    """'EO Run Club' -> 'ER'. Nothing given, nothing drawn."""
    words = [w for w in re.split(r"[^0-9A-Za-z]+", str(name or "")) if w]
    return "".join(w[0] for w in words[:2]).upper()


def _lower_third(name_id: str = "lt-name", role_id: str = "lt-role") -> dict:
    return {"fields": {
        "name": _text(40, "Your name", ("id", name_id)),
        "role": _text(48, "Your role", ("id", role_id)),
    }}


def _follow_card(count_field: str) -> dict:
    return {"fields": {
        "name": _text(30, "Your name", ("cls", "display-name", 0)),
        "handle": _text(30, "@yourhandle", ("cls", "handle", 0)),
        count_field: _text(24, "", ("cls", "follower-count", 0)),
    }}


def _handwritten(key: str, ghost: str, max_len: int) -> dict:
    return {"fields": {key: _text(max_len, ghost, ("js", key))}}


LOOKS: dict[str, dict] = {
    "lt-accent-underline": _lower_third(),
    "lt-clean-bar": _lower_third(),
    "lt-color-block": _lower_third(),
    "lt-dark-card": _lower_third(),
    "lt-mask-reveal": _lower_third(),
    "lt-side-rule": _lower_third(),
    "lt-soft-pill": _lower_third(),
    "lt-stack-bars": _lower_third(),
    "lt-bold-block": _lower_third(role_id="lt-tag"),
    "lt-kicker-name": {"fields": {
        "kicker": _text(28, "Your label", ("id", "lt-kicker")),
        "name": _text(40, "Your name", ("id", "lt-name")),
    }},
    # Reads `name` and `role` as composition variables, and falls back to
    # the sample when one is missing -- so the sample itself is rewritten too.
    "lt-neon-border": {"fields": {
        "name": _text(40, "Your name", ("id", "nb-name"), ("var", "name"),
                      ("lit", "Dr. Maya Chen")),
        "role": _text(48, "Your role", ("id", "nb-role"), ("var", "role"),
                      ("lit", "Host · Neuroscientist")),
    }},
    "lower-third-bild": {"fields": {
        "headline": _text(40, "YOUR HEADLINE", ("var", "TXT_MAIN_1_Line"),
                          ("lit", "BILD EXKLUSIV")),
        "subline": _text(48, "Your second line", ("var", "TXT_SUB"),
                         ("lit", "Sonderbericht")),
    }},
    "news-ticker": {"fields": {
        "headline": _text(60, "Your headline", ("id", "nt-headline")),
        "label": _text(14, "Breaking", ("id", "nt-label")),
        "desk": _text(24, "", ("cls", "nt-desk", 0)),
        # A pill with its own background: left empty it is still a pill.
        "time": {**_text(12, "", ("id", "nt-time")), "hide_empty": True},
        "items": {"type": "lines", "max_lines": 4, "max": 70,
                  "ghost": ["Your first ticker line", "Your second ticker line"],
                  "at": [("ticker", "nt-ticker-track")]},
    }},
    "yt-lower-third": {"fields": {
        "channel": _text(30, "Your channel", ("cls", "channel-name", 0)),
        "subscribers": _text(24, "", ("cls", "subscriber-count", 0)),
    }},
    "instagram-follow": _follow_card("followers"),
    "tiktok-follow": _follow_card("followers"),
    "x-post": {"fields": {
        "name": _text(30, "Your name", ("cls", "display-name", 0)),
        "handle": _text(30, "@yourhandle", ("cls", "handle", 0)),
        "body": _text(240, "Your post goes here.", ("cls", "tweet-body", 0)),
        "time": _text(30, "", ("cls", "timestamp", 0)),
        "replies": _text(8, "", ("cls", "metric-count", 0)),
        "reposts": _text(8, "", ("cls", "metric-count", 1)),
        # The page bumps the like count when the heart is clicked. A typed
        # count has no "one more" to bump to, so it holds still.
        "likes": _text(8, "", ("id", "like-count"), ("lit", "11.0K")),
        "views": _text(8, "", ("cls", "metric-count", 3)),
    }},
    "reddit-post": {"fields": {
        "subreddit": _text(30, "r/yoursubreddit", ("cls", "subreddit-name", 0)),
        "author": _text(40, "", ("cls", "post-author", 0)),
        "title": _text(120, "Your post title", ("cls", "post-title", 0)),
        "body": _text(240, "", ("cls", "post-body", 0)),
        "votes": _text(8, "", ("id", "vote-count"), ("lit", "4.3k")),
        "comments": _text(8, "", ("raw", "<span>328</span>", "<span>{}</span>")),
    }},
    "spotify-card": {"fields": {
        "track": _text(40, "Your track", ("id", "track-name")),
        "artist": _text(40, "Artist", ("id", "artist-name")),
    }},
    "macos-notification": {"fields": {
        "app": _text(24, "App name", ("cls", "app-name", 0)),
        "title": _text(60, "Your notification", ("cls", "notification-title", 0)),
        "body": _text(140, "", ("cls", "notification-body", 0)),
    },
        # The letters on the app icon were the registry's own initials.
        "derived": [(("raw", "              HF\n", "              {}\n"), "app", _initials)]},
    "yt-comment-card": {"fields": {
        "comments": {
            "type": "rows", "max_rows": 3, "required": ("username", "text"),
            "cols": {
                "username": {"type": "text", "max": 30},
                "text": {"type": "text", "max": 120},
                "time": {"type": "text", "max": 20},
                "likes": {"type": "number", "min": 0, "max": 999_999_999},
            },
            "ghost": [{"username": "@yourviewer", "text": "Your comment goes here."}],
            "at": [("comments",)],
        },
    }},
    "camcorder-hud": {"fields": {
        "date": _text(16, "", ("cls", "ch-date", 0)),
        "mode": _text(16, "", ("cls", "ch-mode", 0)),
    }},
    "hw-title": _handwritten("text", "your words here", 60),
    "hw-write-title": _handwritten("text", "your words here", 40),
    "hw-text-cloud": _handwritten("text", "your words here", 60),
    "hw-path-text": _handwritten("text", "your words here", 60),
    # These three ship as a "self-preview": the drawing over a full-frame
    # gradient, and for the callout a grey box reading "subject" standing in
    # for whatever you would circle. Rendered as an overlay that stage covers
    # the whole video, so it is taken out every time.
    "hw-box-label": {"fields": {"label": _text(24, "Label", ("js", "label"))},
                     "always": [('<div id="hw-bx-scene"></div>', "")]},
    "hw-callout-circle": {"fields": {"label": _text(24, "look here", ("js", "label"))},
                          "always": [('<div id="hw-co-scene"></div>', ""),
                                     ('<div id="hw-co-target">subject</div>',
                                      '<div id="hw-co-target" style="background:none"></div>')]},
    "hw-arrow": {"fields": {}, "always": [('<div id="hw-ar-scene"><span>point at things</span></div>', "")]},
}

# The app's own title page already reads `text` as a variable, so it only
# needs to say so; nothing in its file has to be rewritten.
NATIVE: dict[str, dict] = {
    "HyperTitle": {"fields": {"text": {"type": "text", "max": 48}}},
}

_KEYS_NOT_FOR_THE_GATE = ("ghost", "at", "hide_empty")


def fields_for(name: str) -> dict:
    """The field specs for one composition, as a recipe would declare them."""
    look = LOOKS.get(name)
    if not look:
        return {}
    return {k: {a: b for a, b in spec.items() if a not in _KEYS_NOT_FOR_THE_GATE}
            for k, spec in look["fields"].items()}


# ---- rewriting the page -------------------------------------------------------

_BLOCKS = re.compile(r"<(script|style)\b[^>]*>.*?</\1\s*>", re.S | re.I)


def _markup_spans(page: str) -> list[tuple[int, int]]:
    """The parts of the page that are markup, i.e. not script or style."""
    out, at = [], 0
    for m in _BLOCKS.finditer(page):
        out.append((at, m.start()))
        at = m.end()
    out.append((at, len(page)))
    return out


def _in(spans, pos: int) -> bool:
    return any(a <= pos < b for a, b in spans)


def _open_tags(page: str, kind: str, key: str):
    k = re.escape(key)
    if kind == "id":
        pat = rf'<([a-zA-Z][\w-]*)\b[^<>]*?\bid="{k}"[^<>]*>'
    elif kind == "cls":
        pat = rf'<([a-zA-Z][\w-]*)\b[^<>]*?\bclass="(?:[^"]*\s)?{k}(?:\s[^"]*)?"[^<>]*>'
    else:
        pat = rf"<({k})\b[^<>]*>"
    spans = _markup_spans(page)
    return [m for m in re.finditer(pat, page) if _in(spans, m.start())]


def _inner(page: str, kind: str, key: str, nth: int = 0) -> tuple[int, int] | None:
    """Where the contents of an element start and end, or None."""
    found = _open_tags(page, kind, key)
    if nth >= len(found):
        return None
    m = found[nth]
    tag, depth = m.group(1), 1
    for t in re.finditer(rf"<(/?){re.escape(tag)}\b[^<>]*>", page[m.end():]):
        if t.group(0).endswith("/>"):
            continue
        depth += -1 if t.group(1) else 1
        if depth == 0:
            return m.end(), m.end() + t.start()
    return None


def _js(value) -> str:
    """A value as a script literal that is also safe inside an attribute."""
    return (json.dumps(value, ensure_ascii=False)
            .replace("<", "\\u003c").replace("'", "\\u0027"))


def _js_prop(key: str) -> re.Pattern:
    return re.compile(rf'(\b{re.escape(key)}\s*:\s*)"(?:[^"\\\n]|\\.)*"')


_COMMENTS = re.compile(r"(\bcomments\s*:\s*)\[.*?\n\s*\](?=\s*,)", re.S)


def _comment_rows(rows) -> list[dict]:
    out = []
    for r in rows:
        name = str(r.get("username") or "")
        letters = re.sub(r"[^A-Za-z0-9]", "", name)[:2].upper() or "?"
        out.append({
            "avatar": None, "initials": letters,
            # A colour for the initials chip, fixed by the name so the same
            # person is the same colour on every render.
            "avatarHue": int(hashlib.md5(name.encode()).hexdigest()[:4], 16) % 360,
            "username": name, "time": str(r.get("time") or ""),
            "text": str(r.get("text") or ""),
            "likes": int(r.get("likes") or 0),
        })
    return out


def _ticker_html(lines) -> str:
    one = "".join(
        f'<span class="nt-item"><span class="nt-separator"></span>'
        f"{_html.escape(str(x), quote=False)}</span>" for x in lines)
    # Twice over: the row scrolls, and the second copy is what is on screen
    # when the first runs out. The sample is laid out the same way.
    return one + one


def _put(page: str, patch: tuple, value) -> tuple[str, bool]:
    """One patch. Returns the page and whether the place was found."""
    kind = patch[0]
    if kind in ("id", "cls", "tag"):
        nth = patch[2] if len(patch) > 2 else 0
        where = _inner(page, kind, patch[1], nth)
        if where is None:
            return page, False
        a, b = where
        return page[:a] + _html.escape(str(value), quote=False) + page[b:], True
    if kind == "ticker":
        where = _inner(page, "id", patch[1])
        if where is None:
            return page, False
        a, b = where
        return page[:a] + _ticker_html(value or []) + page[b:], True
    if kind == "js":
        new, n = _js_prop(patch[1]).subn(lambda m: m.group(1) + _js(str(value)), page)
        return new, n > 0
    if kind == "raw":
        # A piece of markup with no id or class to find it by.
        return page.replace(patch[1], patch[2].format(_html.escape(str(value), quote=False))), patch[1] in page
    if kind == "lit":
        old = json.dumps(patch[1], ensure_ascii=False)
        return page.replace(old, _js(str(value))), old in page
    if kind == "comments":
        new, n = _COMMENTS.subn(
            lambda m: m.group(1) + _js(_comment_rows(value or [])), page, count=1)
        return new, n > 0
    return page, True          # "var": nothing in the page to rewrite


def _empty(spec: dict):
    return [] if spec.get("type") in ("lines", "rows") else ""


_AVATAR = re.compile(r'<img\b[^>]*\bclass="avatar"[^>]*>')


def _initial_avatar(tag: str, name) -> str:
    """The same <img>, showing a plain circle with the name's first letter."""
    letter = next((ch for ch in str(name or "") if ch.isalnum()), "").upper()
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
           '<rect width="100" height="100" fill="#8A8F98"/>'
           '<text x="50" y="50" dy=".35em" text-anchor="middle" '
           'font-family="Arial, Helvetica, sans-serif" font-size="48" '
           f'font-weight="700" fill="#FFFFFF">{_html.escape(letter)}</text></svg>')
    src = "data:image/svg+xml;utf8," + urllib.parse.quote(svg)
    tag = re.sub(r'\ssrc="[^"]*"', lambda _m: f' src="{src}"', tag, count=1)
    return re.sub(r'\salt="[^"]*"', ' alt=""', tag, count=1)


def apply(page: str, name: str, values: dict | None) -> tuple[str, dict]:
    """The composition with its content rewritten.

    `values` is what came through the gate. Returns (page, variables), the
    variables being for compositions that read some of their content that
    way. A composition this module does not know is returned untouched.
    """
    look = LOOKS.get(name)
    if not look:
        return page, {}
    given = {k: v for k, v in (values or {}).items() if k in look["fields"]}
    variables: dict = {}
    hidden: list[str] = []
    # The profile picture is the registry's own: its maker's logo, on what
    # is about to be somebody else's follow card. There is no picture field
    # here yet, so the circle gets the name's initial instead.
    page = _AVATAR.sub(lambda m: _initial_avatar(m.group(0), given.get("name") or given.get("channel")), page)
    for key, spec in look["fields"].items():
        if key in given:
            value = given[key]
        elif given:
            value = _empty(spec)       # something was typed; this was not
        else:
            value = spec.get("ghost") or _empty(spec)
        for patch in spec["at"]:
            if patch[0] == "var":
                variables[patch[1]] = value
            else:
                page, _ = _put(page, patch, value)
                if not value and spec.get("hide_empty") and patch[0] in ("id", "cls"):
                    hidden.append(("#" if patch[0] == "id" else ".") + patch[1])
    if hidden:
        rule = "<style>" + ", ".join(hidden) + " { display: none !important; }</style>"
        page = page.replace("</head>", rule + "</head>", 1) if "</head>" in page else rule + page
    for patch, source, make in look.get("derived", ()):
        page, _ = _put(page, patch, make(given.get(source)))
    for old, new in look.get("always", ()):
        page = page.replace(old, new)
    return page, variables


def check(page: str, name: str) -> list[str]:
    """Every place this module points at that the page no longer has."""
    look = LOOKS.get(name)
    if not look:
        return [f"{name}: no slots declared"]
    missing = []
    for key, spec in look["fields"].items():
        probe = ["probe one", "probe two"] if spec.get("type") == "lines" else (
            [{"username": "@probe", "text": "probe"}] if spec.get("type") == "rows"
            else "probe")
        for patch in spec["at"]:
            if patch[0] == "var":
                if patch[1] not in page:
                    missing.append(f"{name}.{key}: variable {patch[1]!r} is not read")
                continue
            _, found = _put(page, patch, probe)
            if not found:
                missing.append(f"{name}.{key}: {patch!r} not found")
    for patch, source, _make in look.get("derived", ()):
        if not _put(page, patch, "P")[1]:
            missing.append(f"{name}: derived from {source}, {patch!r} not found")
    for old, _new in look.get("always", ()):
        if old not in page:
            missing.append(f"{name}: {old!r} not found")
    return missing
