"""The talking-head effects say what they take, and keep being themselves.

"Giant word behind you", the stamp, the comment box: each is a ready-made
scene with one word in it. The word was only reachable as a quoted phrase
inside a description, so the panel showed a "describe it" box whose Redo
sent the prose back through the matcher -- and an edit that dropped the
effect's name replaced the effect with an improvised drawing.
"""
import sys
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BURNER))

import look_copy  # noqa: E402

STUDIO = BURNER / "static" / "studio.js"


@pytest.fixture
def client(app_mod):
    return app_mod.app.test_client()


def _rec(app_mod, rid):
    return next(r for r in app_mod._effects_wired() if r["id"] == rid)


def _texts(spec):
    return [layer["text"] for layer in spec["layers"] if layer.get("type") == "text"]


def test_every_effect_with_words_declares_them(app_mod):
    by = {r["id"]: r for r in app_mod._effects_wired()}
    assert set(app_mod._EFFECTS_FIELDS) <= set(by), "a field spec for an effect that is not wired"
    for rid in ("backdrop-word", "spotlight", "reject-stamp", "comment-box", "huge-strike"):
        assert list(by[rid]["fields"]) == ["text"]
    assert by["todo"]["fields"]["items"]["type"] == "lines"
    assert "fields" not in by["orbit"]


def test_every_field_has_a_label_and_a_hint(app_mod):
    assert look_copy.uncovered(app_mod._effects_wired()) == []
    for rec in app_mod._effects_wired():
        assert (look_copy.LOOKS.get(rec["id"]) or {}).get("title"), (
            f"{rec['id']} is titled by its file name")


def test_typed_words_are_what_is_drawn(app_mod):
    rec = _rec(app_mod, "backdrop-word")
    named = app_mod._effects_content(rec, "backdrop word", {"text": "Don't blink", "junk": 1})
    assert named == {"text": "Don't blink"}, "an apostrophe used to end the phrase"
    assert _texts(app_mod._effects_motion_spec(rec, "backdrop word", None, named)) == ["DON'T BLINK"]


def test_a_description_still_works_and_is_recorded(app_mod):
    rec = _rec(app_mod, "reject-stamp")
    assert app_mod._effects_content(rec, 'reject stamp "DENIED"', None) == {"text": "DENIED"}
    assert app_mod._effects_content(rec, "reject stamp", None) == {"text": "REJECT"}
    assert _texts(app_mod._effects_motion_spec(rec, 'reject stamp "DENIED"', None)) == ["DENIED"]


def test_the_spotlight_has_no_made_up_word(app_mod):
    rec = _rec(app_mod, "spotlight")
    assert app_mod._effects_content(rec, "spotlight", {}) == {}
    assert _texts(app_mod._effects_motion_spec(rec, "spotlight", None)) == []


def test_the_checklist_draws_only_the_lines_given(app_mod):
    rec = _rec(app_mod, "todo")
    named = app_mod._effects_content(rec, "todo list", {"items": ["Film", "Edit"]})
    assert named == {"items": ["Film", "Edit"]}
    assert _texts(app_mod._effects_motion_spec(rec, "todo list", None, named)) == ["Film", "Edit"]
    assert app_mod._effects_content(rec, 'todo list "a, b"', None) == {"items": ["a", "b", "Three"]}


def test_fields_endpoint_describes_an_effect(client):
    d = client.get("/looks/fields?engine=effects&id=backdrop-word").get_json()
    assert d["editable"] is True and d["title"] == "Giant word behind you"
    assert [(f["name"], f["label"]) for f in d["list"]] == [("text", "Word")]
    assert "WATCH THIS" in d["list"][0]["hint"]
    assert client.get("/looks/fields?engine=effects&id=orbit").get_json()["editable"] is False
    assert client.get("/looks/fields?engine=effects&id=nope").status_code == 404


def test_render_keeps_the_effect_and_changes_the_word(client, app_mod, monkeypatch, tmp_path):
    seen = {}

    def fake(spec, description, canvas, fps=30, fell_back_from=None):
        seen["spec"] = spec
        return {"asset_id": "a" * 32, "kind": "video", "cached": False,
                "duration": float(spec["duration"]), "box": {"x": 0, "y": 0, "w": 1, "h": 1},
                "device": {"kind": "animation", "engine": "motion", "description": description}}

    monkeypatch.setattr(app_mod, "_render_motion_asset", fake)
    r = client.post("/looks/render", json={
        "engine": "effects", "look_id": "huge-strike", "content": {"text": "maybe"}})
    d = r.get_json()
    assert r.status_code == 200, d
    dev = d["device"]
    assert dev["engine"] == "effects" and dev["composition"] == "huge-strike"
    assert dev["look_id"] == "huge-strike" and dev["content"] == {"text": "maybe"}
    assert "MAYBE" in _texts(seen["spec"])
    assert client.post("/looks/render", json={
        "engine": "effects", "look_id": "orbit", "content": {}}).status_code == 400


def test_the_panel_offers_fields_before_the_describe_box():
    js = STUDIO.read_text(encoding="utf-8")
    typed = js.index('c.device.engine === "effects" && (c.device.look_id || c.device.composition)')
    prose = js.index('if (c.device.kind === "animation") {')
    assert typed < prose
    assert "/looks/fields?engine=effects&id=" in js
    assert "function describedContent(" in js, "an older clip would open with an empty box"
