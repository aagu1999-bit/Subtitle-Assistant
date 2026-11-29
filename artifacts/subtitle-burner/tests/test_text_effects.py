"""remocn's single-slot text animations, behind one composition.

Eleven looks in the picker rendered the literal "WATCH THIS" -- the
placeholder of a 25-line in-house sketch. These twelve are remocn's, they
take the project's own words and draw in the project's own colour.

Twelve and not more, for a reason worth recording. Of remocn's 467
components that need no new dependency, 416 have a distinct content
signature and 408 are one-offs: a `{connector, entries, finale, roll}`
scene shares a wrapper with nothing. Only these took exactly one prop,
`text`, which is what lets one composition drive all of them.

Fourteen qualified on props and two were dropped after rendering them:
`staggered-fade-up` and `ruler-align` paint a full-frame opaque background
-- measured at 100% opaque against 0.4-0.7% for every other one -- so as an
overlay they hide the video completely. No prop turns a standalone scene
into an overlay.
"""
import ast
import importlib
import re
import sys
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent
LOOKS = BURNER.parent / "remotion-overlays" / "src" / "looks"
VENDOR = BURNER.parent / "remotion-overlays" / "src" / "vendor" / "remocn"
sys.path.insert(0, str(BURNER))
app = importlib.import_module("app")

TEXT_RECIPES = [r for r in app.REMOTION_RECIPES if r.get("composition") == "TextEffect"]


def test_twelve_text_effects_are_wired():
    assert len(TEXT_RECIPES) == 12
    assert len(list((VENDOR / "text").iterdir())) == 12


def test_the_two_opaque_ones_are_not_shipped():
    """They would hide the video. Rendered and measured, not guessed."""
    manifest = (LOOKS / "text-effects.ts").read_text(encoding="utf-8")
    for bad in ("staggered-fade-up", "ruler-align"):
        assert f'"{bad}":' not in manifest, f"{bad} paints an opaque background"
        assert not (VENDOR / "text" / bad).exists()
    assert "100% opaque" in manifest, "the reason they went is not written down"


def test_every_recipe_resolves_to_a_vendored_style():
    manifest = (LOOKS / "text-effects.ts").read_text(encoding="utf-8")
    for r in TEXT_RECIPES:
        assert r["style"], f"{r['id']} names no style"
        assert f'"{r["style"]}":' in manifest, f"{r['id']} -> {r['style']} missing"
        assert (VENDOR / "text" / r["style"]).is_dir()


def test_the_style_reaches_the_props(app_style="soft-blur-in"):
    rec = next(r for r in TEXT_RECIPES if r["style"] == app_style)
    props = app._remotion_look_props(rec, 'say "hello"', None, {"text": "hello"})
    assert props["style"] == app_style, "every one would render the default"
    assert props["text"] == "hello"


def test_a_recipe_without_a_style_is_unaffected():
    """Fifty-five recipes go through _remotion_look_props. Only the ones
    that share a composition may gain a style key."""
    rec = next(r for r in app.REMOTION_RECIPES if r["id"] == "SplitText")
    assert "style" not in app._remotion_look_props(rec, 'say "HI"', None)


def test_the_render_uses_the_composition_not_the_recipe_id(monkeypatch):
    """TextSoftBlurIn is a recipe id; TextEffect is the composition. Asking
    Remotion for the id would fail on every one of the twelve."""
    seen = []
    monkeypatch.setattr(app, "_render_remotion_webm",
                        lambda comp, *a, **k: seen.append(comp))
    monkeypatch.setattr(app, "_write_asset_meta", lambda *a, **k: None)
    rec = TEXT_RECIPES[0]
    try:
        app._make_remotion_look(rec, "x", {"canvas": "9x16"}, 2.0, {"text": "hi"})
    except Exception:
        pass
    assert seen == ["TextEffect"], seen


def test_the_words_are_content_not_a_quoted_guess():
    for r in TEXT_RECIPES:
        assert r.get("fields", {}).get("text"), f"{r['id']} cannot be told its words"


def test_each_carries_its_remocn_provenance():
    for r in TEXT_RECIPES:
        assert r["remocn"] == r["style"]
        links = app.remocn_links(r["remocn"])
        assert links["install"] == f"@remocn/{r['style']}"


def test_trigger_words_are_tuples_not_strings():
    """("blur out up") is a string, not a tuple, and every character of it
    becomes a trigger token."""
    for r in TEXT_RECIPES:
        assert isinstance(r["words"], tuple), f"{r['id']}: {r['words']!r}"
        assert all(isinstance(w, str) and w for w in r["words"])


def test_no_trigger_word_collides_with_an_existing_look():
    others = [r for r in app.REMOTION_RECIPES if r.get("composition") != "TextEffect"]
    taken = {w.lower() for r in others for w in r["words"]}
    clash = [(r["id"], w) for r in TEXT_RECIPES for w in r["words"] if w.lower() in taken]
    assert not clash, f"trigger words already in use: {clash}"


def test_a_preview_exists_so_the_poster_is_not_empty():
    for r in TEXT_RECIPES:
        prev = r.get("preview") or {}
        assert prev.get("text"), f"{r['id']} would warm with no words"
        assert prev.get("style") == r["style"]


def test_the_vendored_text_tree_carries_the_licence():
    missing = [f.name for f in (VENDOR / "text").rglob("*.ts*")
               if "Vendored from https://github.com/Remocn/remocn (MIT)"
               not in f.read_text(encoding="utf-8")[:900]]
    assert not missing, missing


# ---------------------------------------------------------------------------
# What the fitter measures must be what the component draws.
#
# TextEffect.tsx fits the text to the box, and `fitText` sees ONLY what it
# is handed: it cannot read the component's CSS. NameLowerThird overflowed
# its plate by exactly one pixel per character -- a 48-character title by
# 48px, a 38-character word by 38px -- purely because its `letterSpacing`
# was never passed to the measurement. So the tracking and the family are
# declared beside the registry in text-effects.ts, and these tests read the
# vendored files and fail if either drifts.
#
# That matters because the vendored tree is a re-download away from
# changing under us: the whole point of src/vendor is that it is remocn
# verbatim. A re-download that changed a letterSpacing would silently make
# every fitted size wrong, with no error anywhere.

TEXT_EFFECTS_TS = (LOOKS / "text-effects.ts").read_text()


def _declared_map(name: str) -> dict[str, str]:
    """Parse a `Record<string, string>` literal out of text-effects.ts."""
    m = re.search(name + r"\s*:\s*Record<string, string>\s*=\s*\{(.*?)\n\};",
                  TEXT_EFFECTS_TS, re.S)
    assert m, f"{name} is not declared in text-effects.ts"
    return dict(re.findall(r'"([^"]+)":\s*"([^"]+)"', m.group(1)))


def _declared_set(name: str) -> set[str]:
    m = re.search(name + r"\s*=\s*new Set<string>\(\[(.*?)\]\);",
                  TEXT_EFFECTS_TS, re.S)
    assert m, f"{name} is not declared in text-effects.ts"
    return set(re.findall(r'"([^"]+)"', m.group(1)))


def _vendored_style(effect_id: str) -> str:
    return (VENDOR / "text" / effect_id / "index.tsx").read_text()


EFFECT_IDS = sorted(p.name for p in (VENDOR / "text").iterdir() if p.is_dir())


@pytest.mark.parametrize("effect_id", EFFECT_IDS)
def test_declared_tracking_matches_the_vendored_file(effect_id):
    declared = _declared_map("TEXT_EFFECT_TRACKING")
    assert effect_id in declared, (
        f"{effect_id} has no entry in TEXT_EFFECT_TRACKING, so TextEffect "
        f"measures it without its letter spacing")
    found = re.findall(r'letterSpacing:\s*"([^"]+)"', _vendored_style(effect_id))
    assert found, f"{effect_id} sets no letterSpacing any more"
    assert len(set(found)) == 1, (
        f"{effect_id} now uses more than one letterSpacing ({sorted(set(found))}) "
        f"-- one declared value can no longer describe it")
    assert declared[effect_id] == found[0], (
        f"{effect_id} draws at letterSpacing {found[0]} but TEXT_EFFECT_TRACKING "
        f"says {declared[effect_id]}, so every fitted size for it is wrong")


@pytest.mark.parametrize("effect_id", EFFECT_IDS)
def test_declared_family_matches_the_vendored_file(effect_id):
    m = re.search(r'TEXT_EFFECT_FONT_FAMILY\s*=\s*\n?\s*"([^"]+)"',
                  TEXT_EFFECTS_TS)
    assert m, "TEXT_EFFECT_FONT_FAMILY is not declared"
    assert m.group(1) in _vendored_style(effect_id), (
        f"{effect_id} no longer draws in TEXT_EFFECT_FONT_FAMILY, so it is "
        f"measured in a font it does not use")


@pytest.mark.parametrize("effect_id", EFFECT_IDS)
def test_nowrap_set_matches_the_vendored_files(effect_id):
    """Which effects can wrap decides HOW they are fitted.

    An effect that cannot wrap has to fit its whole string on one line. An
    effect that can wrap is fitted into four lines instead -- forcing its
    string onto one would shrink a title that was always going to take
    three. Getting this backwards is not a crash, just a title nobody can
    read, so it is pinned here.
    """
    declared = _declared_set("TEXT_EFFECT_NOWRAP")
    drawn_nowrap = bool(re.search(r'whiteSpace:\s*"nowrap"',
                                  _vendored_style(effect_id)))
    assert (effect_id in declared) == drawn_nowrap, (
        f"{effect_id}: vendored file "
        f"{'sets' if drawn_nowrap else 'does not set'} whiteSpace:nowrap, but "
        f"TEXT_EFFECT_NOWRAP {'omits' if drawn_nowrap else 'includes'} it")


def test_the_registry_and_the_tracking_cover_the_same_effects():
    ids = set(re.findall(r'^\s*"([a-z-]+)":\s*[A-Z]',
                         TEXT_EFFECTS_TS[TEXT_EFFECTS_TS.index("TEXT_EFFECTS:"):
                                         TEXT_EFFECTS_TS.index("DEFAULT_TEXT_EFFECT")],
                         re.M))
    assert ids, "could not parse TEXT_EFFECTS"
    assert ids == set(_declared_map("TEXT_EFFECT_TRACKING")), (
        "an effect is registered but has no tracking declared (or the other "
        "way round) -- it would be fitted with the wrong metrics")
