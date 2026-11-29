"""Every look that takes words lets the user change them.

Two failure modes, both silent, which is why these are behavioural tests
and not a check that the key exists:

  1. A recipe declares a field the component does not read. The validated
     value lands in props under a name nothing uses, the prose guess
     survives, and the user's own words never appear. No error anywhere.
  2. A recipe keeps only the prose regex. The model is never told the
     field exists, so it sends a sentence and `_quoted_look_text` takes
     the first quoted phrase -- or the placeholder, if there is none.

So each test below supplies content and asserts the prop the COMPONENT
reads actually changed. A misnamed field fails, because the prose value
is still sitting there.
"""
import app
import pytest

RECIPES = {r["id"]: r for r in app.REMOTION_RECIPES}

# The prop each prose branch of _remotion_look_props writes. A migrated
# recipe has to declare a field under exactly this name or its content
# goes nowhere.
PROSE_KEY = {
    "text": "text",
    "count": "to",
    "words": "words",
    "cards": "labels",
    "shots": "caption",
}

# ProfileCard is the one recipe that deliberately does NOT declare its
# prose key. It takes name/handle/views/likes instead, because it used to
# receive one string and fake the rest -- the avatar was the name's first
# letter and the follower counts were hardcoded. Its `props: "text"` is
# only still there so a bare sentence keeps working.
PROSE_KEY_EXEMPT = {"ProfileCard"}

SHADERS = ("Aurora", "SoftAurora", "Silk", "Beams", "Particles", "Lightning",
           "LiquidChrome", "Galaxy", "LightRays", "Plasma")

WITH_PROPS = sorted(r["id"] for r in app.REMOTION_RECIPES if r.get("props"))


def _props(rec_id, desc="", content=None):
    return app._remotion_look_props(RECIPES[rec_id], desc, None, content)


@pytest.mark.parametrize("rec_id", WITH_PROPS)
def test_prose_recipe_declares_the_prop_it_draws(rec_id):
    """A prose look must also declare its field, or the model is never told."""
    if rec_id in PROSE_KEY_EXEMPT:
        pytest.skip("declares richer fields instead; see PROSE_KEY_EXEMPT")
    rec = RECIPES[rec_id]
    key = PROSE_KEY[rec["props"]]
    assert key in (rec.get("fields") or {}), (
        f"{rec_id} draws props[{key!r}] from the prose regex but declares no "
        f"{key!r} field, so the model is never told it can set it")


@pytest.mark.parametrize("rec_id", WITH_PROPS)
def test_declared_content_replaces_the_prose_guess(rec_id):
    """Supplying content must change the prop the component reads."""
    if rec_id in PROSE_KEY_EXEMPT:
        pytest.skip("covered by the ProfileCard fields tests")
    rec = RECIPES[rec_id]
    kind, key = rec["props"], PROSE_KEY[rec["props"]]
    sent = {
        "text": "THE USERS OWN WORDS",
        "count": 4242,
        "words": ["ALPHA", "BETA"],
        "cards": ["Alpha", "Beta"],
        "shots": "the users own caption",
    }[kind]
    guessed = _props(rec_id, 'a look that says "GUESSED FROM PROSE"')[key]
    got = _props(rec_id, 'a look that says "GUESSED FROM PROSE"',
                 {key: sent})[key]
    assert got == sent, f"{rec_id}: content did not reach props[{key!r}]"
    assert got != guessed, (
        f"{rec_id}: props[{key!r}] is unchanged by content -- the field is "
        f"probably named something the component does not read")


@pytest.mark.parametrize("rec_id", WITH_PROPS)
def test_prose_still_works_with_no_content(rec_id):
    """Migrating must not break the person who just types a sentence."""
    rec = RECIPES[rec_id]
    key = PROSE_KEY[rec["props"]]
    p = _props(rec_id, 'make one that says "STILL WORKS"')
    assert p.get(key), f"{rec_id}: prose fallback produced no {key!r}"


def test_no_recipe_is_left_on_prose_alone():
    """The whole point of the migration: no look is regex-only any more."""
    stranded = sorted(r["id"] for r in app.REMOTION_RECIPES
                      if r.get("props") and not r.get("fields"))
    assert stranded == [], (
        f"these looks can only be driven by a quoted phrase: {stranded}")


@pytest.mark.parametrize("rec_id", SHADERS)
def test_shaders_declare_no_content(rec_id):
    """An abstract background has nothing to carry -- keep it that way.

    These are the ten looks that take no content because there is none to
    take: a shader draws no words. Bolting a text field onto one would
    advertise a slot the component cannot draw, and would also pull it
    into fit_check.py, which would then render a background and assert
    something about text that is not there.
    """
    rec = RECIPES[rec_id]
    assert not rec.get("fields"), f"{rec_id} is a shader; it draws no text"
    assert not rec.get("props"), f"{rec_id} is a shader; it draws no text"


def test_shader_list_here_matches_the_recipes():
    """So a new shader cannot quietly escape the test above."""
    contentless = sorted(r["id"] for r in app.REMOTION_RECIPES
                         if not r.get("fields") and not r.get("props"))
    assert contentless == sorted(SHADERS), (
        "a look takes no content but is not in SHADERS -- if it really has "
        "nothing to draw, add it; if it does, give it fields")
