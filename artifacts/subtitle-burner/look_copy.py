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
    "role": {"label": "Role", "hint": "The smaller line under the name."},
    "followers": {"label": "Followers",
                  "hint": "Drawn exactly as typed — 47.5K followers. Empty "
                          "draws no count."},
    "body": {"label": "Body", "hint": "The main text."},
    "label": {"label": "Label", "hint": "The handwritten word beside the shape."},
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

# ---- the Hyperframes graphics -------------------------------------------------
#
# Their content used to be the registry's sample ("Dr. Maya Chen"), fixed in
# the HTML. hyperframes_slots.py is what lets them take words; this is the
# words about them.

_LOWER_THIRD = "A name and a role, low on the screen. Leave one empty and only the other is drawn."
_COUNT = "Drawn exactly as typed — 1.2K. Empty draws nothing."

LOOKS.update({
    "HyperTitle": {"title": "Title", "about": "A big title in the middle of the frame."},
    "LowerThirdBild": {
        "title": "News lower third",
        "about": "A bold two-line strap across the bottom, tabloid style.",
        "fields": {
            "headline": {"label": "Headline", "hint": "The big line, usually in capitals."},
            "subline": {"label": "Second line", "hint": "The smaller line under it."},
        },
    },
    "LtKickerName": {
        "title": "Lower third: label and name",
        "about": "A small label above a name, low on the screen.",
        "fields": {
            "kicker": {"label": "Small label",
                       "hint": "The short line above the name, like Episode 12."},
            "name": {"hint": "The big line."},
        },
    },
    "NewsTicker": {
        "title": "News ticker",
        "about": "A headline with a scrolling row of short lines under it, "
                 "like a news channel.",
        "more_label": "Small print",
        "fields": {
            "headline": {"label": "Headline", "hint": "The big line."},
            "items": {"label": "Ticker lines",
                      "hint": "Short lines that scroll past under the headline.",
                      "item": "line"},
            "label": {"label": "Tag",
                      "hint": "The coloured tag beside the ticker, like Breaking.",
                      "more": True},
            "desk": {"label": "Desk name",
                     "hint": "Small text beside the Live dot, like Global Desk. "
                             "Empty draws none.", "more": True},
            "time": {"label": "Clock", "hint": "Drawn as typed, like 09:41 UTC. "
                                               "Empty draws none.", "more": True},
        },
    },
    "YtLowerThird": {
        "title": "YouTube channel tag",
        "about": "Your channel name with a Subscribe button that gets clicked.",
        "fields": {
            "channel": {"label": "Channel name", "hint": "The bold line."},
            "subscribers": {"label": "Subscribers",
                            "hint": "Drawn exactly as typed — 82.2K subscribers. "
                                    "Empty draws no count."},
        },
    },
    "InstagramFollow": {
        "title": "Instagram follow card",
        "about": "A profile with a Follow button that gets tapped. The circle "
                 "shows the first letter of the name — it cannot take a photo yet.",
        "fields": {"name": {"hint": "The bold name. Short names fit on one line; "
                                    "longer ones wrap."}},
    },
    "TiktokFollow": {
        "title": "TikTok follow card",
        "about": "A profile with a Follow button that gets tapped. The circle "
                 "shows the first letter of the name — it cannot take a photo yet.",
        "fields": {"name": {"hint": "The bold name. Short names fit on one line; "
                                    "longer ones wrap."}},
    },
    "XPost": {
        "title": "X post",
        "about": "One post in the style of X. Counts you leave empty are not drawn.",
        "more_label": "Time and counts",
        "fields": {
            "name": {"hint": "The bold name on the post."},
            "body": {"label": "Post", "hint": "What the post says."},
            "time": {"label": "Time and date",
                     "hint": "Drawn as typed, like 1:10 PM · Apr 7, 2026.", "more": True},
            "replies": {"label": "Replies", "hint": _COUNT, "more": True},
            "reposts": {"label": "Reposts", "hint": _COUNT, "more": True},
            "likes": {"label": "Likes", "hint": _COUNT, "more": True},
            "views": {"label": "Views", "hint": _COUNT, "more": True},
        },
    },
    "RedditPost": {
        "title": "Reddit post",
        "about": "One post in the style of Reddit.",
        "more_label": "Author and counts",
        "fields": {
            "subreddit": {"label": "Subreddit", "hint": "Like r/newjersey."},
            "title": {"label": "Post title", "hint": "The big line."},
            "body": {"label": "Post text", "hint": "The paragraph under the title. Optional."},
            "author": {"label": "Author line",
                       "hint": "Drawn as typed, like u/someone · 3h.", "more": True},
            "votes": {"label": "Votes", "hint": _COUNT, "more": True},
            "comments": {"label": "Comments", "hint": _COUNT, "more": True},
        },
    },
    "SpotifyCard": {
        "title": "Spotify card",
        "about": "A now-playing card with a track and an artist.",
        "fields": {
            "track": {"label": "Track", "hint": "The big line."},
            "artist": {"label": "Artist", "hint": "The smaller line under it."},
        },
    },
    "MacosNotification": {
        "title": "Mac notification",
        "about": "A notification banner that slides in at the top right.",
        "fields": {
            "app": {"label": "App name", "hint": "The small name at the top of the banner."},
            "title": {"label": "Title", "hint": "The bold line."},
            "body": {"label": "Message", "hint": "The text under the title. Optional."},
        },
    },
    "YtCommentCard": {
        "title": "YouTube comments",
        "about": "One to three comments that type themselves on screen.",
        "fields": {
            "comments": {
                "label": "Comments", "hint": "They appear in this order.",
                "item": "comment",
                "cols": {
                    "username": {"label": "Who", "hint": "Their @name."},
                    "text": {"label": "Comment", "hint": "What they wrote."},
                    "time": {"label": "When", "hint": "Drawn as typed, like 2 days ago."},
                    "likes": {"label": "Likes", "hint": "A whole number."},
                },
            },
        },
    },
    "CamcorderHud": {
        "title": "Camcorder overlay",
        "about": "A home-video look: REC light, a running counter and a date stamp.",
        "fields": {
            "date": {"label": "Date stamp",
                     "hint": "Bottom corner, drawn as typed — DEC 05 2026. "
                             "Empty draws none."},
            "mode": {"label": "Mode text",
                     "hint": "Small text by the counter, like SP · 16:9. Empty draws none."},
        },
    },
    "HwTitle": {"title": "Handwritten title",
                "about": "Your words in chalk handwriting, appearing word by word."},
    "HwWriteTitle": {"title": "Handwritten title, written on",
                     "about": "Your words written on stroke by stroke, as if by a pen."},
    "HwTextCloud": {"title": "Handwritten speech bubble",
                    "about": "Your words inside a hand-drawn speech bubble."},
    "HwPathText": {"title": "Handwriting along a curve",
                   "about": "Your words written along a wavy line across the frame."},
    "HwBoxLabel": {"title": "Hand-drawn box with a label",
                   "about": "A hand-drawn box around something, with a word above it."},
    "HwCalloutCircle": {"title": "Hand-drawn circle with a label",
                        "about": "A hand-drawn circle around something, with a word beside it."},
    "HwArrow": {"title": "Hand-drawn arrow",
                "about": "A hand-drawn arrow. It has no words, so there is nothing to type."},
})

# The talking-head effects. Each is a ready-made scene with one thing to
# type, and several are drawn BEHIND the speaker -- worth saying, because
# from a list of field names nobody could tell.
LOOKS.update({
    "backdrop-word": {
        "title": "Giant word behind you",
        "about": "One huge word that rises up behind you.",
        "fields": {"text": {"label": "Word", "hint": "One or two short words work best. Drawn in "
                            "capitals. Left empty, it says WATCH THIS."}}},
    "spotlight": {
        "title": "Spotlight",
        "about": "The frame goes dark around you, like the lights going down. A word above you is optional.",
        "fields": {"text": {"label": "Word", "hint": "Drawn in capitals above you. Left empty, "
                            "only the dimming is drawn."}}},
    "reject-stamp": {
        "title": "Reject stamp",
        "about": "A red stamp slams onto the middle of the screen.",
        "fields": {"text": {"label": "Stamp word", "hint": "Up to 16 letters, drawn in capitals. "
                            "Left empty, it says REJECT."}}},
    "comment-box": {
        "title": "Comment box",
        "about": "A comment that types itself out at the bottom of the screen, then gets a heart.",
        "fields": {"text": {"label": "Comment", "hint": "What the comment says. Left empty, it says nice."}}},
    "huge-strike": {
        "title": "Struck-through word",
        "about": "A huge word behind you with a red line drawn through it.",
        "fields": {"text": {"label": "Word", "hint": "Drawn in capitals. Left empty, it says NO."}}},
    "todo": {
        "title": "Checklist",
        "about": "A card behind you with up to three lines, each ticked off in turn.",
        "fields": {"items": {"label": "Lines", "item": "line",
                             "hint": "Up to three short lines. Left empty, it says One, Two, Three."}}},
    "orbit": {"title": "Photos orbiting your head",
              "about": "Photos circle around your head. It has no words, so there is nothing to type."},
    "lean-in": {"title": "Lean in",
                "about": "A quick push-in on you. It has no words, so there is nothing to type."},
})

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
    # Families named by a prefix: "TextBlurOutUp" -> "Text: blur out up",
    # "LtCleanBar" -> "Lower third: clean bar".
    family = {"Text": "Text", "Lt": "Lower third", "Caption": "Captions"}.get(words[0] if words else "")
    if family and len(words) > 1:
        return f"{family}: " + " ".join(w.lower() for w in words[1:])
    return humanize(rec.get("id") or "Graphic")


def look_about(rec: dict) -> str:
    copy = LOOKS.get(rec.get("id") or "") or {}
    if copy.get("about"):
        return copy["about"]
    fields = rec.get("fields") or {}
    if (rec.get("id") or "").startswith("Lt") and set(fields) == {"name", "role"}:
        return _LOWER_THIRD
    if rec.get("group") == "Captions":
        # True, and worth saying where it is seen: these play the sample
        # sentence the component shipped with.
        return ("Animated captions in this style. They play a built-in "
                "sample sentence — they do not read your transcript, so "
                "there is nothing to type here.")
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
