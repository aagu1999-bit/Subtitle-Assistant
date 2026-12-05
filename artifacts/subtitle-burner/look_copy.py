"""What a placed graphic is, and what each of its settings does, in words.

The properties panel used to be built from the recipes' own key names:
a graphic was headed "SearchResults" and its settings were "Count Label",
"Placeholder" and "Top Label". Those are the names of props in a React
component. They say nothing about what the graphic is or where on it a
setting ends up, which is the only thing the person editing it wants to
know.

This module is the missing sentence for each of them. It holds no logic
about what a look accepts -- `fields` on the recipe is still the single
source for that, and the gate still reads only that. Everything here is
copy: a name for the look, one line saying what it draws, and for every
field a label, where it shows up, and what is drawn if it is left empty.

`describe(rec)` merges the copy over the recipe's field specs and returns
them as an ORDERED list, because the recipe's order is the order a person
would fill them in and a JSON object does not keep it.

tests/test_look_copy.py fails when a recipe gains a field that has no
copy here, so a new look cannot ship with a setting nobody can read.
"""
from __future__ import annotations

import re

PICTURE_HINT = ("Type what to find (“a tennis court”), or the name of a "
                "picture you uploaded. Not a web address.")

# ---- shared copy, by field name ---------------------------------------------
#
# Used when a look says nothing more specific. `blank` is what is drawn when
# the box is left empty -- only stated where that is known.

FIELDS: dict[str, dict] = {
    "text": {"label": "Words", "hint": "What it says on screen."},
    "caption": {"label": "Caption", "hint": "The line of text above the pictures."},
    "to": {"label": "Lands on", "hint": "The number it counts up to."},
    "prefix": {"label": "Before the number", "hint": "Up to 3 characters, like $."},
    "suffix": {"label": "After the number", "hint": "Up to 3 characters, like % or k."},
    "name": {"label": "Name", "hint": "The big line on the card."},
    "handle": {"label": "Handle", "hint": "Their @name."},
    "avatar": {"label": "Profile picture", "hint": PICTURE_HINT},
    "avatarUrl": {"label": "Profile picture", "hint": PICTURE_HINT},
    "avatarSrc": {"label": "Channel picture", "hint": PICTURE_HINT},
    "coverUrl": {"label": "Banner picture",
                 "hint": "The wide picture across the top. " + PICTURE_HINT},
    "likes": {"label": "Likes", "hint": "Drawn exactly as typed — 340, 1.2K."},
    "views": {"label": "Views", "hint": "Drawn exactly as typed — 124k views."},
    "labels": {"label": "Cards", "hint": "The word on each card.", "item": "card"},
    "words": {"label": "Words", "hint": "They take turns in the same spot.",
              "item": "word"},
    "spoken": {"label": "Caption lines",
               "hint": "The words shown, a few at a time. Fix a word here if "
                       "it was heard wrong.",
               "item": "line"},
    "messages": {"label": "Messages",
                 "hint": "One chat bubble each, arriving in this order.",
                 "item": "message"},
    "photos": {"label": "Photos", "hint": PICTURE_HINT, "item": "photo"},
    "items": {"label": "Screenshots", "hint": PICTURE_HINT, "item": "screenshot"},
}

# ---- copy per look ------------------------------------------------------------
#
# `fields` overrides the shared copy above. A field marked `more` is tucked
# under a fold: it has a sensible value already and most people never touch
# it. `more_label` names the fold.

LOOKS: dict[str, dict] = {
    "SerpCard": {
        "title": "Google result card",
        "about": "One real Google result, shown as a card. It runs the search "
                 "you type and draws exactly what came back — nothing here "
                 "is typed onto the card.",
        "more_label": "Shorten what it shows",
        "fields": {
            "query": {"label": "What to search",
                      "hint": "Typed into Google as it is. Change it and press "
                              "Apply to run a new search."},
            "pick": {"label": "Which result",
                     "hint": "1 is the top result, 2 the one under it, and so on."},
            "title": {"label": "Shorten the title", "more": True,
                      "hint": "Keep only part of the real title. Words that "
                              "are not in it are refused, not drawn."},
            "snippet": {"label": "Shorten the description", "more": True,
                        "hint": "Keep only part of the real description. Words "
                                "that are not in it are refused, not drawn."},
            "highlighted": {"label": "Words in bold", "more": True, "item": "phrase",
                            "hint": "Phrases from the description to draw in "
                                    "bold. Each must appear in it."},
        },
    },
    "SearchResults": {
        "title": "Search list",
        "about": "A search box types your words, then your list drops in "
                 "under it. You write the list — it is not a real search. "
                 "For a real result, use the Google result card.",
        "more_label": "Small print",
        "fields": {
            "query": {"label": "Search words",
                      "hint": "Typed into the search box, letter by letter."},
            "results": {
                "label": "List",
                "hint": "What drops in under the search box, top to bottom.",
                "item": "line",
                "cols": {
                    "title": {"label": "Name", "hint": "The main line."},
                    "detail": {"label": "Under it",
                               "hint": "Smaller grey line. Optional."},
                    "score": {"label": "Score",
                              "hint": "Optional, 0 to 1. Shows as a number on "
                                      "the right (0.9 shows 90) and puts the "
                                      "highest first. Empty shows no number."},
                },
            },
            "placeholder": {"label": "Grey text before typing",
                            "hint": "Sits in the search box until the first "
                                    "letter lands.",
                            "blank": "Search the docs", "more": True},
            "countLabel": {"label": "Line above the list",
                           "hint": "{n} turns into how many lines there are.",
                           "blank": "{n} results", "more": True},
            "topLabel": {"label": "Tag on the first line",
                         # No `blank`: what an empty box draws depends
                         # on whether the list has scores, and one sentence
                         # saying both is clearer than two that disagree.
                         "hint": "A small badge. With scores it says “Best "
                                 "match” unless you type something else. "
                                 "Without scores it only shows if you type "
                                 "one here.",
                         "more": True},
        },
    },
    "ClaudeChat": {
        "title": "AI chat prompt",
        "about": "Cuts away to a chat box where your prompt types itself and "
                 "sends. It fills the whole frame — it does not sit over you.",
        "more_label": "Small print",
        "fields": {
            "prompt": {"label": "Prompt", "hint": "The message that types itself."},
            "placeholder": {"label": "Grey text before typing",
                            "hint": "Sits in the box until the prompt starts.",
                            "more": True},
            "modelName": {"label": "Model name",
                          "hint": "The small model label on the box, like Opus.",
                          "more": True},
            "modelTier": {"label": "Plan badge",
                          "hint": "The tag beside the model name, like Max.",
                          "more": True},
        },
    },
    "YoutubeSubscribeNudge": {
        "title": "YouTube subscribe nudge",
        "about": "A subscribe button with your channel on it, the kind that "
                 "pops up mid-video.",
        "fields": {
            "channelName": {"label": "Channel name", "hint": "The bold line."},
            "channelHandle": {"label": "Handle", "hint": "Like @yourchannel."},
        },
    },
    "YoutubeCommentHighlight": {
        "title": "YouTube comment",
        "about": "One comment, shown the way it looks under a video.",
        "fields": {
            "comment": {"label": "Comment", "hint": "What they wrote."},
            "author": {"label": "Who wrote it", "hint": "Their name or @handle."},
            "avatarUrl": {"label": "Their picture"},
        },
    },
    "NameLowerThird": {
        "title": "Name tag",
        "about": "A name and a role, low on the screen.",
        "fields": {
            "personName": {"label": "Name", "hint": "The big line."},
            "title": {"label": "Role", "hint": "The smaller line under the name."},
        },
    },
    "NumberCounter": {
        "title": "Counting number",
        "about": "A big number that counts up and lands on your figure.",
    },
    "CountUp": {
        "title": "Count up",
        "about": "A number that counts up and lands on your figure.",
    },
    "BitsCounter": {
        "title": "Counter card",
        "about": "A card with a number that counts up to your figure.",
    },
    "VerticalBarChart": {
        "title": "Bar chart",
        "about": "Bars that grow one after another, left to right.",
        "fields": {
            "bars": {
                "label": "Bars", "hint": "One bar each, left to right.",
                "item": "bar",
                "cols": {
                    "label": {"label": "Label", "hint": "Under the bar."},
                    "value": {"label": "Value", "hint": "How tall it is."},
                    "highlighted": {"label": "Stand out",
                                    "hint": "Draws this bar in your brand colour."},
                },
            },
        },
    },
    "LineChart": {
        "title": "Line chart",
        "about": "A line drawn through your points, left to right.",
        "fields": {
            "series": {
                "label": "Points", "hint": "One point each, left to right.",
                "item": "point",
                "cols": {
                    "label": {"label": "Label", "hint": "Along the bottom."},
                    "value": {"label": "Value", "hint": "How high the point sits."},
                },
            },
            "unit": {"label": "Unit",
                     "hint": "Added after the numbers on the side, like % or k. "
                             "Up to 4 characters."},
        },
    },
    "WordHighlightCaptions": {
        "title": "Highlight captions",
        "about": "Captions where the word being said lights up.",
    },
    "PoppingWordCaptions": {
        "title": "Popping captions",
        "about": "Captions where each word pops in as it is said.",
    },
    "PolaroidPictures": {
        "title": "Polaroid photos",
        "about": "Your pictures as a loose stack of polaroids.",
    },
    "OnScreenMessages": {
        "title": "Text messages",
        "about": "Chat bubbles that arrive one after another.",
    },
    "RotatingText": {
        "title": "Rotating words",
        "about": "Words that take turns in the same spot.",
    },
    "XFollowCard": {
        "title": "X profile card",
        "about": "A profile in the style of X, with a Follow button. Anything "
                 "left empty is filled with a sample, so fill in what matters.",
        "more_label": "More of the profile",
        "fields": {
            "bio": {"label": "Bio", "hint": "The paragraph under the name."},
            "post": {"label": "Pinned post", "hint": "The post shown under the profile."},
            "verified": {"label": "Verified tick",
                         "hint": "Draws the blue tick beside the name."},
            "location": {"label": "Location", "hint": "Next to the pin icon.",
                         "more": True},
            "website": {"label": "Website", "hint": "Next to the link icon.",
                        "more": True},
            "joined": {"label": "Joined", "hint": "Drawn as typed, like March 2019.",
                       "more": True},
            "coverUrl": {"more": True},
        },
    },
    "ProfileCard": {
        "title": "Profile card",
        "about": "A card with a name, a handle and two numbers. Anything left "
                 "empty is simply not drawn.",
    },
    "LooksLikeThis": {
        "title": "Looks like this",
        "about": "Your screenshots fanned out as phones, under a line of text.",
    },
    "ScreenshotTour": {
        "title": "Screenshot tour",
        "about": "Your screenshots as phones, popping forward one at a time.",
    },
    "CardSwap": {"title": "Card swap",
                 "about": "A few cards that swap places, one word on each."},
    "CardStack": {"title": "Card stack",
                  "about": "A stack of cards, one word on each."},
    "CircularCarousel": {"title": "Card carousel",
                         "about": "Cards going round in a circle, one word on each."},
    "BounceCards": {"title": "Bouncing cards",
                    "about": "Cards that bounce in, one word on each."},
    "SpotlightCard": {"title": "Spotlight card",
                      "about": "A card with your words, lit by a moving spotlight."},
    "GlassSurface": {"title": "Glass card",
                     "about": "Your words on a frosted glass panel."},
    "TiltedCard": {"title": "Tilted card",
                   "about": "Your words on a card that tilts in 3D."},
    "HoloCard": {"title": "Holographic card",
                 "about": "Your words on a card with a holographic sheen."},
}

_CAMEL = re.compile(r"([a-z0-9])([A-Z])")


def _spaced(name: str) -> str:
    return _CAMEL.sub(r"\1 \2", str(name)).replace("_", " ").replace("-", " ")


def humanize(name: str) -> str:
    """'personName' -> 'Person name'. The last resort, never the plan."""
    t = _spaced(name).strip().lower()
    return t[:1].upper() + t[1:]


def look_title(rec: dict) -> str:
    copy = LOOKS.get(rec.get("id") or "") or {}
    if copy.get("title"):
        return copy["title"]
    words = _spaced(rec.get("id") or "").split()
    if len(words) > 1 and words[0] == "Text":
        # The eleven text styles: "TextBlurOutUp" -> "Text: blur out up".
        return "Text: " + " ".join(w.lower() for w in words[1:])
    return humanize(rec.get("id") or "Graphic")


def look_about(rec: dict) -> str:
    copy = LOOKS.get(rec.get("id") or "") or {}
    if copy.get("about"):
        return copy["about"]
    fields = rec.get("fields") or {}
    if not fields:
        return "A moving background. It draws no words, so there is nothing to type."
    if list(fields) == ["text"]:
        return "Animated text. It shows the words you type, in this style."
    return "A graphic that draws what you fill in below."


def _field_copy(look_id: str, name: str) -> dict:
    out = dict(FIELDS.get(name) or {})
    out.update(((LOOKS.get(look_id) or {}).get("fields") or {}).get(name) or {})
    return out


def describe(rec: dict) -> dict:
    """A look as the panel should show it.

    Returns {"title", "about", "more_label", "fields": [...]}; each field is
    the recipe's own spec plus `name`, `label`, `hint` and, where they apply,
    `blank`, `more`, `item` and labelled `cols`.
    """
    look_id = rec.get("id") or ""
    out = []
    for name, spec in (rec.get("fields") or {}).items():
        copy = _field_copy(look_id, name)
        f = {k: v for k, v in spec.items() if k != "cols"}
        f["name"] = name
        f["label"] = copy.get("label") or humanize(name)
        # Copy written for THIS look wins. A hint on the recipe is a terse
        # note that also goes to the model ("trim only -- must be part of
        # the real title"); it is the fallback, ahead of the shared copy.
        own = ((LOOKS.get(look_id) or {}).get("fields") or {}).get(name) or {}
        f["hint"] = own.get("hint") or spec.get("hint") or copy.get("hint") or ""
        if spec.get("type") in ("picture", "pictures") and not f["hint"]:
            f["hint"] = PICTURE_HINT
        for key in ("blank", "item"):
            if copy.get(key):
                f[key] = copy[key]
        if copy.get("more"):
            f["more"] = True
        if spec.get("type") == "rows":
            col_copy = copy.get("cols") or {}
            required = set(spec.get("required") or spec.get("cols", {}).keys())
            f["cols"] = [
                {**cspec, "name": cname,
                 "label": (col_copy.get(cname) or {}).get("label") or humanize(cname),
                 "hint": (col_copy.get(cname) or {}).get("hint") or "",
                 "required": cname in required}
                for cname, cspec in (spec.get("cols") or {}).items()
            ]
            f["required"] = sorted(required)
        out.append(f)
    return {
        "title": look_title(rec),
        "about": look_about(rec),
        "more_label": (LOOKS.get(look_id) or {}).get("more_label") or "More options",
        "fields": out,
    }


def uncovered(recipes) -> list[str]:
    """Fields that would reach the panel with a made-up label or no hint."""
    missing = []
    for rec in recipes:
        look_id = rec.get("id") or ""
        for name, spec in (rec.get("fields") or {}).items():
            copy = _field_copy(look_id, name)
            if not copy.get("label"):
                missing.append(f"{look_id}.{name}: no label")
            if not (spec.get("hint") or copy.get("hint")
                    or spec.get("type") in ("picture", "pictures")):
                missing.append(f"{look_id}.{name}: no hint")
            if spec.get("type") == "rows":
                for cname in (spec.get("cols") or {}):
                    c = (copy.get("cols") or {}).get(cname) or {}
                    if not c.get("label") or not c.get("hint"):
                        missing.append(f"{look_id}.{name}.{cname}: column has no copy")
    return missing
