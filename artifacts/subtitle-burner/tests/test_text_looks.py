"""The text looks say what the user said, and nobody else's name.

Four looks had their words written into the component body, so every render
in every project showed the same ones:

    name-lower-third          "Alex Morgan" / "Creative Developer"
    on-screen-messages        a three-bubble exchange about Berlin
    youtube-comment-highlight "@alexrenders", a comment, and "2.4K" likes
    youtube-subscribe-nudge   "Remotion" / "@remotion", wearing Remotion's logo

Two of them reached outside the machine to do it:

  * youtube-comment-highlight.element.tsx fetched a photograph of a real
    person from images.unsplash.com at render time and drew it as the
    commenter's avatar. Where the host is unreachable -- this container, and
    any deploy with an egress policy -- the whole look failed to render
    instead. That was one of the two posters that could not be warmed.
  * youtube-subscribe-nudge advertised Remotion's own channel, logo included.

The rule is the one the invented view counts established: a look shows what
it was given, or it does not show it. The like count is the sharpest case --
unsupplied, the thumb now renders with no number beside it.
"""
import importlib
import re
import sys
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent
LOOKS = BURNER.parent / "remotion-overlays" / "src" / "looks"
sys.path.insert(0, str(BURNER))


@pytest.fixture(scope="module")
def app_mod():
    return importlib.import_module("app")


@pytest.fixture(scope="module")
def recs(app_mod):
    return {r["id"]: r for r in app_mod.REMOTION_RECIPES}


def code(path: Path) -> str:
    """Source with every comment removed.

    Four times this session an assertion that a string was gone was satisfied
    by the comment explaining why it went -- including a {/* ... */} JSX block
    whose middle lines start with ordinary prose, which a line-by-line
    stripper sails straight past. So: block comments first, then line ones.
    """
    src = path.read_text(encoding="utf-8")
    src = re.sub(r"\{\s*/\*.*?\*/\s*\}", "", src, flags=re.S)   # {/* jsx */}
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)             # /* block */
    keep = []
    for line in src.splitlines():
        if line.strip().startswith("//"):
            continue
        keep.append(line)
    return "\n".join(keep)


def content_of(app_mod, props):
    return {k: v for k, v in props.items() if k not in app_mod.tokens.as_props()}


LOOKS_UNDER_TEST = ("NameLowerThird", "OnScreenMessages",
                    "YoutubeCommentHighlight", "YoutubeSubscribeNudge")


# ---- nothing reaches outside the machine to render ---------------------------

def test_no_look_fetches_an_image_from_the_internet_at_render_time():
    """A remote src is two failures in one: the look dies where the host is
    blocked, and where it is not, it draws someone else's picture."""
    bad = []
    for f in sorted(LOOKS.rglob("*.tsx")) + sorted(LOOKS.rglob("*.ts")):
        if "vendor" in f.parts:
            continue
        for n, line in enumerate(code(f).splitlines(), 1):
            for m in re.finditer(r'src=\{?["\']https?://([^/"\']+)', line):
                bad.append(f"{f.relative_to(LOOKS)}:{n}: {m.group(1)}")
            for m in re.finditer(r'(?:avatarSrc|avatarUrl|coverUrl|src)\s*=\s*["\']https?://([^/"\']+)', line):
                bad.append(f"{f.relative_to(LOOKS)}:{n}: {m.group(1)}")
    assert not bad, "images fetched from the network while rendering:\n" + "\n".join(sorted(set(bad)))


def test_the_comment_avatar_is_optional_and_draws_without_one():
    src = code(LOOKS / "youtube-comment-highlight.element.tsx")
    assert "images.unsplash.com" not in src
    assert "avatarUrl ?" in src, "there is no fallback when no avatar is given"


def test_the_subscribe_nudge_does_not_advertise_remotion():
    el = code(LOOKS / "youtube-subscribe-nudge.element.tsx")
    wrap = code(LOOKS / "YoutubeSubscribeNudge.tsx")
    assert "remotion.media" not in el, "still fetches Remotion's logo"
    assert "remotion-logo" not in wrap, "still ships Remotion's logo as the avatar"
    assert ">\n\t\t\t\t\t\t\tRemotion\n" not in el and "@remotion\n" not in el, \
        "still names Remotion as the channel"


# ---- the words are content ---------------------------------------------------

@pytest.mark.parametrize("rid", LOOKS_UNDER_TEST)
def test_the_look_declares_what_it_needs(recs, rid):
    assert recs[rid].get("fields"), f"{rid} still cannot be told anything"


@pytest.mark.parametrize("rid", LOOKS_UNDER_TEST)
def test_given_nothing_the_look_is_unchanged(app_mod, recs, rid):
    got = content_of(app_mod, app_mod._remotion_look_props(recs[rid], "a look", None, None))
    assert got == {} or all(v for v in got.values()), got
    for key in recs[rid]["fields"]:
        assert key not in got, f"{rid} invented a {key}"


def test_a_name_and_title_reach_the_lower_third(app_mod, recs):
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs["NameLowerThird"], "", None,
        {"personName": "Monita Kai", "title": "Founder, Lagos"}))
    assert got["personName"] == "Monita Kai" and got["title"] == "Founder, Lagos"


def test_a_comment_and_its_author_reach_the_highlight(app_mod, recs):
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs["YoutubeCommentHighlight"], "", None,
        {"comment": "Best edit tool I have used.", "author": "@monitakai", "likes": "18"}))
    assert got["comment"] == "Best edit tool I have used."
    assert got["author"] == "@monitakai" and got["likes"] == "18"


def test_the_channel_reaches_the_subscribe_nudge(app_mod, recs):
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs["YoutubeSubscribeNudge"], "", None,
        {"channelName": "Monita Kai", "channelHandle": "@monitakai"}))
    assert got["channelName"] == "Monita Kai" and got["channelHandle"] == "@monitakai"


# ---- a list of plain lines ---------------------------------------------------

def test_the_messages_reach_the_bubbles(app_mod, recs):
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs["OnScreenMessages"], "", None,
        {"messages": ["Did the render finish?", "Two minutes ago.", "Ship it."]}))
    assert got["messages"] == ["Did the render finish?", "Two minutes ago.", "Ship it."]


def test_more_messages_than_bubbles_are_dropped(app_mod, recs):
    """The layout is built around exactly three, alternating sides."""
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs["OnScreenMessages"], "", None, {"messages": [f"m{i}" for i in range(9)]}))
    assert len(got["messages"]) == 3


def test_a_message_is_cut_to_what_a_bubble_holds(app_mod, recs):
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs["OnScreenMessages"], "", None, {"messages": ["x" * 400]}))
    assert len(got["messages"][0]) == 70


def test_lines_that_are_not_strings_are_dropped(app_mod, recs):
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs["OnScreenMessages"], "", None,
        {"messages": [{"text": "nope"}, ["also nope"], "yes"]}))
    assert got["messages"] == ["yes"]


def test_messages_that_are_not_a_list_are_ignored(app_mod, recs):
    for junk in ("one two three", 5, {"a": 1}):
        got = content_of(app_mod, app_mod._remotion_look_props(
            recs["OnScreenMessages"], "", None, {"messages": junk}))
        assert "messages" not in got, f"{junk!r} was accepted"


# ---- the components read the props -------------------------------------------

@pytest.mark.parametrize("element,literal", [
    ("name-lower-third.element.tsx", "Alex Morgan"),
    ("youtube-comment-highlight.element.tsx", "@alexrenders"),
])
def test_a_baked_name_is_only_a_default_now(element, literal):
    src = code(LOOKS / element)
    uses = [n for n, line in enumerate(src.splitlines(), 1)
            if literal in line and "DEFAULT_" not in line]
    assert not uses, f"{element} still draws {literal!r} directly at line(s) {uses}"


@pytest.mark.parametrize("wrapper,props", [
    ("NameLowerThird.tsx", ["personName", "title"]),
    ("OnScreenMessages.tsx", ["messages"]),
    ("YoutubeCommentHighlight.tsx", ["comment", "author", "avatarUrl", "likes"]),
    ("YoutubeSubscribeNudge.tsx", ["channelName", "channelHandle", "avatarSrc"]),
])
def test_the_wrapper_forwards_every_field_it_takes(wrapper, props):
    src = code(LOOKS / wrapper)
    for p in props:
        assert f"{p}={{{p}}}" in src, f"{wrapper} validates {p} and then drops it"


def test_every_declared_field_is_a_prop_the_wrapper_passes(app_mod, recs):
    """The recurring bug in this repo: the capability exists and nothing
    reads it. A field the recipe declares, the gate validates, and no
    component ever receives is exactly that shape."""
    wrappers = {"NameLowerThird": "NameLowerThird.tsx",
                "PolaroidPictures": "PolaroidPictures.tsx",
                "OnScreenMessages": "OnScreenMessages.tsx",
                "YoutubeCommentHighlight": "YoutubeCommentHighlight.tsx",
                "YoutubeSubscribeNudge": "YoutubeSubscribeNudge.tsx",
                "VerticalBarChart": "VerticalBarChart.tsx",
                "LineChart": "LineChart.tsx",
                "NumberCounter": "NumberCounter.tsx"}
    missing = []
    for rid, wrapper in wrappers.items():
        src = code(LOOKS / wrapper)
        for field in recs[rid].get("fields", {}):
            if f"{field}={{{field}}}" not in src:
                missing.append(f"{rid}.{field}")
    assert not missing, "declared, validated, and never delivered: " + ", ".join(missing)


# ---- several pictures, through our own staging -------------------------------

def test_the_polaroids_take_photos_through_staging(app_mod, recs, monkeypatch):
    """Three frames, three subjects, one staging call -- and what reaches the
    component is a file we fetched, never the model's own string."""
    seen = {}

    def fake_stage(queries, want=3, **kw):
        seen["queries"] = list(queries)
        seen["generate"] = kw.get("generate")
        return ([{"id": f"p{i}", "src": f"staged/p{i}.png", "kind": "image"}
                 for i in range(len(seen["queries"]))], [])

    monkeypatch.setattr(app_mod, "_remotion_stage_photos", fake_stage)
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs["PolaroidPictures"], "", None,
        {"photos": ["a market in Lagos", "https://evil.example/x.png", "a studio"]}))
    assert got["photos"] == ["staged/p0.png", "staged/p1.png", "staged/p2.png"]
    assert seen["queries"][1] == "https://evil.example/x.png", "not staged at all"
    assert seen["generate"] is False, "a photo nobody has would be invented"


def test_more_photos_than_frames_are_dropped(app_mod, recs, monkeypatch):
    monkeypatch.setattr(app_mod, "_remotion_stage_photos",
                        lambda q, **k: ([{"id": str(i), "src": f"s{i}.png", "kind": "image"}
                                         for i, _ in enumerate(q)], []))
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs["PolaroidPictures"], "", None, {"photos": [f"shot {i}" for i in range(10)]}))
    assert len(got["photos"]) == 3, "the look has three frames"


def test_photos_that_are_not_a_list_are_ignored(app_mod, recs, monkeypatch):
    monkeypatch.setattr(app_mod, "_remotion_stage_photos",
                        lambda q, **k: ([{"id": "a", "src": "a.png", "kind": "image"}], []))
    for junk in ("one photo", 7, {"a": 1}):
        got = content_of(app_mod, app_mod._remotion_look_props(
            recs["PolaroidPictures"], "", None, {"photos": junk}))
        assert "photos" not in got, f"{junk!r} was accepted as a photo list"


def test_a_single_picture_and_a_list_can_be_staged_together(app_mod, recs, monkeypatch):
    """One batched call has to put each src back where it came from."""
    monkeypatch.setattr(app_mod, "_remotion_stage_photos",
                        lambda q, **k: ([{"id": str(i), "src": f"s{i}.png", "kind": "image"}
                                         for i, _ in enumerate(q)], []))
    rec = {"id": "Mixed", "fields": {
        "photos": {"type": "pictures", "max_items": 2},
        "avatarUrl": {"type": "picture"},
    }}
    got = content_of(app_mod, app_mod._remotion_look_props(
        rec, "", None, {"avatarUrl": "a face", "photos": ["one", "two"]}))
    assert isinstance(got["avatarUrl"], str), "the single picture became a list"
    assert got["photos"] == ["s1.png", "s2.png"], got["photos"]


def test_a_photo_entry_that_is_not_a_subject_is_dropped(app_mod, recs, monkeypatch):
    """Without the guard, str({"a": 1}) becomes the staging query
    "{'a': 1}" -- a nonsense search that quietly fills a polaroid frame."""
    seen = {}

    def fake_stage(queries, want=3, **kw):
        seen["queries"] = list(queries)
        return ([{"id": str(i), "src": f"s{i}.png", "kind": "image"}
                 for i, _ in enumerate(seen["queries"])], [])

    monkeypatch.setattr(app_mod, "_remotion_stage_photos", fake_stage)
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs["PolaroidPictures"], "", None,
        {"photos": ["a market in Lagos", {"nope": 1}, ["also nope"]]}))
    assert seen["queries"] == ["a market in Lagos"], seen["queries"]
    assert got["photos"] == ["s0.png"]


# ---- the caption looks ------------------------------------------------------

CAPTION_LOOKS = ("WordHighlightCaptions", "PoppingWordCaptions")


@pytest.mark.parametrize("rid", CAPTION_LOOKS)
def test_a_caption_look_can_be_told_what_was_said(app_mod, recs, rid):
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs[rid], "", None, {"spoken": ["I", "built", "this", "in", "one", "weekend"]}))
    assert got["spoken"] == ["I", "built", "this", "in", "one", "weekend"]


@pytest.mark.parametrize("rid", CAPTION_LOOKS)
def test_a_caption_look_given_nothing_keeps_its_demo_line(app_mod, recs, rid):
    got = content_of(app_mod, app_mod._remotion_look_props(recs[rid], "", None, None))
    assert "spoken" not in got


@pytest.mark.parametrize("wrapper", ["WordHighlightCaptions.tsx", "PoppingWordCaptions.tsx"])
def test_the_demo_line_is_only_a_fallback_now(wrapper):
    """It was the wrapper, not the element, that was hardcoded: `captions` is
    a required prop on both elements and the wrapper always passed the same
    seven tokens."""
    src = code(LOOKS / wrapper)
    assert "DEMO_CAPTIONS" in src, "the demo line is not named as a fallback"
    assert "captionsFromWords(spoken" in src, "spoken words never become captions"
    # the demo array must not be what is passed when words were supplied
    passed = src[src.index("captions={"):src.index("combineTokensWithinMilliseconds")]
    assert "spoken" in passed, f"{wrapper} still hands over a fixed array"


def test_words_become_captions_spread_across_the_clip():
    """The helper is TypeScript, so this reads it rather than running it --
    enough to catch the shape going wrong."""
    src = code(LOOKS / "captions-from-words.ts")
    assert "timestampMs" in src and "startMs" in src and "endMs" in src
    assert "confidence: null" in src, "@remotion/captions requires the field"
    assert "filter" in src, "empty words would become empty caption tokens"
    assert "durationInFrames / fps" in src, "timings are not tied to the clip"


# ---- no vendored brand default reaches a render ------------------------------
#
# The guard above is `test_the_subscribe_nudge_does_not_advertise_remotion`,
# and it is hardcoded to ONE look and ONE brand. So it could not possibly
# catch the next instance, and did not: XFollowCard shipped remocn's own
# name, handle, product pitch, location, website, join date AND a
# verification badge, because the vendored component defaults every one of
# them and the wrapper overrode only the two image URLs. The picker's
# poster was an advert for remocn, and an unfilled card in someone's video
# carried remocn's identity rather than theirs.
#
# This is the general form. A vendored component may default whatever it
# likes -- it is third-party code and is kept verbatim on purpose -- but
# any default that names its own brand has to be overridden by OUR wrapper
# before it can reach a frame.

BRAND_TOKENS = ("remocn", "remotion")

# `prop = "value"` in a destructured parameter list, which is how all of
# these components declare their defaults.
_DEFAULT_RE = re.compile(r'^\s*(\w+)\s*=\s*"([^"]*)"\s*,\s*$', re.M)


def _branded_defaults(path: Path) -> dict[str, str]:
    """Props a vendored file defaults to something naming its own brand."""
    out = {}
    for prop, value in _DEFAULT_RE.findall(path.read_text()):
        low = value.lower()
        if any(b in low for b in BRAND_TOKENS):
            out[prop] = value
    return out


def _wrappers_importing(vendor_dir: Path) -> list[Path]:
    """Our own files under looks/ that import from this vendored module."""
    needle = vendor_dir.name
    found = []
    for f in sorted(LOOKS.rglob("*.tsx")):
        if f"vendor/{vendor_dir.parent.name}/{needle}" in f.read_text() \
                or f'/{needle}"' in f.read_text():
            found.append(f)
    return found


VENDOR_ROOT = BURNER.parent / "remotion-overlays" / "src" / "vendor"
VENDORED = sorted(p for p in VENDOR_ROOT.rglob("index.tsx")
                  if _branded_defaults(p))


def test_there_is_something_to_check():
    """If this ever empties, the test below is silently passing on nothing."""
    assert VENDORED, (
        "no vendored component declares a branded default any more -- if "
        "that is real, delete this test; if the parser broke, fix it")


@pytest.mark.parametrize("vendored", VENDORED, ids=lambda p: p.parent.name)
def test_a_wrapper_overrides_every_branded_default(vendored):
    branded = _branded_defaults(vendored)
    wrappers = _wrappers_importing(vendored.parent)
    assert wrappers, (
        f"{vendored.parent.name} declares branded defaults {sorted(branded)} "
        f"but no wrapper under looks/ imports it -- if it is rendered at all, "
        f"those defaults reach the frame unchallenged")
    text = "\n".join(code(w) for w in wrappers)
    missed = sorted(
        prop for prop in branded
        if not re.search(rf'\b{re.escape(prop)}=\{{', text))
    assert not missed, (
        f"{vendored.parent.name} defaults {missed} to its own brand "
        f"({', '.join(repr(branded[p]) for p in missed)}) and no wrapper "
        f"overrides them, so that is what renders when the user supplies "
        f"nothing -- somebody else's identity in their video")


def test_the_follow_card_claims_no_verification_it_was_not_given():
    """remocn defaults `verified` to true, so every card drew a blue check.

    Not a brand string, so the test above cannot see it, but the same
    wrong: a look may not award a credential any more than it may invent
    a follower count, which this repo already forbids.
    """
    wrap = code(LOOKS / "XFollowCard.tsx")
    assert re.search(r'verified=\{props\.verified \?\? false\}', wrap), \
        "XFollowCard does not force `verified` off, so remocn's default true wins"


# A brand name does not have to be a DEFAULT to reach the screen. remocn's
# x-follow-card hardcoded its pinned post -- "Shipping something new today.
# Built entirely with Remotion and a lot of coffee." -- as literal JSX, not
# a prop, so no wrapper could override it and the test above could not see
# it. It rendered in the picker's poster and in anyone's video.
#
# `test_no_look_renders_a_statistic_it_was_not_given` would have been the
# natural home for this, and it skips `vendor` entirely. Vendored code is
# exactly where a third party's own branding lives, so skipping it is
# backwards for this particular question.

# `from "x"` ANYWHERE in the line, not just at its start: a multi-line
# import puts the specifier on a line beginning with `}`, which is how 33
# files came back "drawing" the word remotion when they were importing it.
_IMPORTY = re.compile(r'(^\s*(import|export\s+\*|const\s+\w+\s*=\s*require)\b'
                      r'|\bfrom\s*["\'])')
# Text between tags, with no expression or nested element in it.
_JSX_TEXT = re.compile(r'>([^<>{}]+)<')
_STRING = re.compile(r'"([^"\\]*(?:\\.[^"\\]*)*)"')


def _is_branded(fragment: str) -> bool:
    low = fragment.lower()
    return any(re.search(rf'\b{b}\b', low) for b in BRAND_TOKENS)


def _drawn_brand_hits(path: Path) -> list[str]:
    """Brand tokens in text this vendored file DRAWS.

    Only string literals and bare JSX text, never whole lines, because a
    line-level scan flags things that are not drawn at all: the MIT
    header, the `RemocnTheme` type, the `useRemocnTheme` hook. Those are
    provenance and identifiers, and remocn's code is SUPPOSED to be full
    of them.

    Default parameters are skipped too -- `name = "remocn"` is drawn only
    if no wrapper overrides it, which is exactly what
    test_a_wrapper_overrides_every_branded_default already decides. Two
    tests failing for one cause would push someone to edit the vendored
    file, and the whole point of vendoring is not having to.

    JSX text is matched over the WHOLE source rather than line by line.
    That is not a detail: the bug this exists for spanned two lines --

        Shipping something new today. Built entirely with Remotion and a lot
        of coffee. More soon.

    -- so the first line held no angle bracket at all, and a per-line
    scan found nothing. The first version of this test passed while
    failing to catch the one case it was written for.
    """
    src = code(path)
    hits = []
    for n, line in enumerate(src.splitlines(), 1):
        if _IMPORTY.search(line) or _DEFAULT_RE.match(line + "\n"):
            continue
        for frag in _STRING.findall(line):
            if _is_branded(frag):
                hits.append(f"{n}: {frag.strip()!r}")
    for m in _JSX_TEXT.finditer(src):
        frag = m.group(1)
        if _is_branded(frag):
            n = src.count("\n", 0, m.start()) + 1
            hits.append(f"{n}: {' '.join(frag.split())!r} (drawn text)")
    return hits


@pytest.mark.parametrize(
    "vendored",
    sorted(VENDOR_ROOT.rglob("*.tsx")),
    ids=lambda p: f"{p.parent.name}/{p.name}")
def test_no_vendored_component_draws_its_own_brand(vendored):
    hits = _drawn_brand_hits(vendored)
    assert not hits, (
        f"{vendored.relative_to(VENDOR_ROOT)} puts its own brand in text it "
        f"draws, so it renders in the user's video and no wrapper can stop "
        f"it:\n  " + "\n  ".join(hits))
