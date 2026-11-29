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
