"""Editing a placed graphic by its fields, not by re-describing it.

Every one of the 57 Remotion looks landed on the timeline as
`device.kind = "animation"` with its real parameters merged away into
`spec.props`. So the properties panel fell into its prose branch and
offered a single "Describe it" box: to change one word you re-described
the whole graphic and let the matcher guess which look you had meant.
The typed `fields` existed, were validated, and were unreachable from
the timeline -- the capability existed and nothing read it.

Two things make the graphic editable, and both are tested here:

  the clip remembers    `look_id` and the validated `content`, kept
                        apart from `props`, which is tokens merged with
                        content and cannot be taken back apart

  a route renders it    /looks/render names the look outright instead of
                        matching prose, and puts the content through the
                        same `_look_content` gate the model's output goes
                        through
"""
import json
import re
import sys
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent
STUDIO = BURNER / "static" / "studio.js"
sys.path.insert(0, str(BURNER))


@pytest.fixture
def stub_render(app_mod, monkeypatch, tmp_path):
    """Record what would be rendered, write a plausible file, render nothing."""
    seen = {}

    def fake(comp, props, out, slow=False):
        seen["comp"] = comp
        seen["props"] = props
        out.write_bytes(b"webm" + b"\0" * 400)

    monkeypatch.setattr(app_mod, "_render_remotion_webm", fake)
    monkeypatch.setattr(app_mod, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "ASSET_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "_remotion_ready", lambda: True)
    return seen


@pytest.fixture
def client(app_mod):
    return app_mod.app.test_client()


def _rec(app_mod, rid):
    return next(r for r in app_mod.REMOTION_RECIPES if r["id"] == rid)


# ---- the clip remembers what it was made from -------------------------------

def test_the_clip_carries_the_look_id_and_its_content(app_mod, stub_render):
    rec = _rec(app_mod, "NameLowerThird")
    out = app_mod._make_remotion_look(
        rec, "lower third", {"canvas": "9x16"}, 3,
        {"personName": "Ada Nkem", "title": "Founder"})
    dev = out["device"]
    assert dev["look_id"] == "NameLowerThird", (
        "without look_id the panel cannot tell which of the 57 looks this is")
    assert dev["content"] == {"personName": "Ada Nkem", "title": "Founder"}, (
        "without the validated content the panel cannot show current values")


def test_the_content_survives_the_overlay_clip(app_mod, stub_render):
    """_device_overlay_clip must not drop it on the way to the timeline."""
    rec = _rec(app_mod, "NameLowerThird")
    info = app_mod._make_remotion_look(rec, "x", {"canvas": "9x16"}, 3,
                                       {"personName": "Ada Nkem"})
    clip = app_mod._device_overlay_clip(info, 1.5)
    assert clip["device"]["look_id"] == "NameLowerThird"
    assert clip["device"]["content"]["personName"] == "Ada Nkem"


def test_content_is_kept_apart_from_props(app_mod, stub_render):
    """props is content merged over the design tokens, so it cannot be
    taken back apart -- which is why `content` is stored separately."""
    rec = _rec(app_mod, "NameLowerThird")
    out = app_mod._make_remotion_look(rec, "x", None, 3, {"personName": "Ada"})
    props = out["device"]["spec"]["props"]
    assert "brandColor" in props, "props really is tokens + content"
    assert "brandColor" not in out["device"]["content"], (
        "content must be what the USER set, not the whole prop bag")


def test_a_picture_field_is_staged_once(app_mod, monkeypatch, tmp_path):
    """The gate stages pictures, so running it twice fetches twice.

    _make_remotion_look validates once and hands the result down rather
    than letting _remotion_look_props validate again.
    """
    calls = []
    monkeypatch.setattr(app_mod, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "ASSET_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "_render_remotion_webm",
                        lambda c, p, o, slow=False: o.write_bytes(b"w" + b"\0" * 400))

    def fake_stage(queries, want=3, floor=1, generate=False):
        calls.append(list(queries))
        return [{"id": "a1", "src": "a1.jpg", "kind": "image"} for _ in queries], []

    monkeypatch.setattr(app_mod, "_remotion_stage_photos", fake_stage)
    rec = _rec(app_mod, "PolaroidPictures")
    app_mod._make_remotion_look(rec, "polaroids", None, 3,
                                {"photos": ["a beach", "a market"]})
    assert len(calls) == 1, (
        f"pictures staged {len(calls)} times -- each one refetches the image "
        f"and registers another asset")


# ---- /looks/fields ----------------------------------------------------------

def test_fields_describes_a_look(client):
    d = client.get("/looks/fields?engine=remotion&id=NameLowerThird").get_json()
    assert d["editable"] is True
    assert set(d["fields"]) == {"personName", "title"}
    assert d["fields"]["personName"]["type"] == "text"


def test_a_shader_says_it_takes_nothing(client):
    d = client.get("/looks/fields?engine=remotion&id=Aurora").get_json()
    assert d["editable"] is False and d["fields"] == {}


def test_a_slow_look_says_so(client):
    """XFollowCard is minutes, not seconds. The panel warns before Apply."""
    assert client.get("/looks/fields?engine=remotion&id=XFollowCard").get_json()["slow"] is True
    assert client.get("/looks/fields?engine=remotion&id=NameLowerThird").get_json()["slow"] is False


def test_an_unknown_look_is_refused(client):
    assert client.get("/looks/fields?engine=remotion&id=NoSuchLook").status_code == 404


def test_another_engine_is_refused_rather_than_answered_empty(client):
    """An engine with no field specs is told so. An empty form would
    silently throw away whatever was typed into it.

    Hyperframes and the talking-head effects used to be refused here.
    Both declare fields now -- test_hyperframes_slots.py, test_effects_fields.py.
    """
    assert client.get("/looks/fields?engine=motion&id=x").status_code == 400


# ---- /looks/render ----------------------------------------------------------

def test_render_names_the_look_instead_of_matching_prose(client, stub_render):
    """The whole point: no prose matching anywhere in this path."""
    r = client.post("/looks/render", json={
        "look_id": "NameLowerThird", "canvas": "9x16", "duration": 3,
        "description": "a completely unrelated sentence about charts",
        "content": {"personName": "Ada Nkem", "title": "Founder"}})
    assert r.status_code == 200
    d = r.get_json()
    assert stub_render["comp"] == "NameLowerThird"
    assert d["clip"]["device"]["content"]["personName"] == "Ada Nkem"


def test_the_gate_still_drops_an_undeclared_key(client, stub_render):
    d = client.post("/looks/render", json={
        "look_id": "NameLowerThird", "duration": 3,
        "content": {"personName": "Ada", "evil": "<script>"}}).get_json()
    assert "evil" not in d["clip"]["device"]["content"]
    assert "evil" not in stub_render["props"]


def test_the_gate_still_caps_text(client, stub_render):
    d = client.post("/looks/render", json={
        "look_id": "NameLowerThird", "duration": 3,
        "content": {"personName": "z" * 500}}).get_json()
    assert len(d["clip"]["device"]["content"]["personName"]) == 40


def test_the_gate_still_clamps_a_number(client, stub_render):
    d = client.post("/looks/render", json={
        "look_id": "NumberCounter", "duration": 3,
        "content": {"to": 10 ** 12}}).get_json()
    assert d["clip"]["device"]["content"]["to"] == 999999999


def test_render_refuses_an_unknown_look(client, stub_render):
    assert client.post("/looks/render", json={"look_id": "NoSuchLook"}).status_code == 404


def test_render_refuses_a_look_with_nothing_to_set(client, stub_render):
    r = client.post("/looks/render", json={"look_id": "Aurora"})
    assert r.status_code == 400 and "no content" in r.get_json()["error"]


def test_render_says_so_when_remotion_cannot_run(client, app_mod, monkeypatch):
    """Not a silent fallback to a drawn animation: the panel asked for
    THIS look by name, so substituting another is not an answer."""
    monkeypatch.setattr(app_mod, "_remotion_ready", lambda: False)
    monkeypatch.setattr(app_mod, "_remotion_status",
                        lambda: {"ok": False, "missing": ["node_modules"]})
    r = client.post("/looks/render", json={
        "look_id": "NameLowerThird", "content": {"personName": "Ada"}})
    assert r.status_code == 503 and "node_modules" in r.get_json()["error"]


# ---- the panel reaches the right branch -------------------------------------

def test_the_remotion_branch_comes_before_the_prose_branch():
    """Ordering is the whole bug.

    These looks carry `kind === "animation"` TOO. If the generic animation
    branch is checked first it wins every time, the typed panel never
    runs, and the symptom is exactly what was reported: a "Describe it"
    box on a graphic that has fields.
    """
    js = STUDIO.read_text(encoding="utf-8")
    typed = js.index('c.device.engine === "remotion" && c.device.look_id')
    prose = js.index('if (c.device.kind === "animation") {')
    assert typed < prose, (
        "the generic animation branch is checked first, so no Remotion look "
        "will ever show its fields")


def test_the_panel_asks_for_the_fields_of_the_look_it_is_showing():
    js = STUDIO.read_text(encoding="utf-8")
    assert "/looks/fields?engine=remotion&id=" in js
    assert '"/looks/render"' in js


@pytest.mark.parametrize("ftype", ["text", "number", "flag", "lines", "rows", "pictures"])
def test_every_field_type_has_a_control(ftype):
    """A field type the panel cannot draw is a field silently uneditable.

    Same rule the prompt follows: advertising a field the UI drops is
    worse than not advertising it.
    """
    js = STUDIO.read_text(encoding="utf-8")
    body = js[js.index("function fieldControl("):js.index("function readFields(")]
    assert f'"{ftype}"' in body or ftype == "text", (
        f"fieldControl draws no control for a {ftype!r} field")


def test_the_panel_covers_every_type_the_gate_accepts(app_mod):
    """Generated from the recipes, so a new field type cannot slip past."""
    used = set()
    for rec in app_mod.REMOTION_RECIPES:
        for spec in (rec.get("fields") or {}).values():
            used.add(spec.get("type"))
            for col in (spec.get("cols") or {}).values():
                used.add(col.get("type"))
    js = STUDIO.read_text(encoding="utf-8")
    body = js[js.index("function fieldControl("):js.index("function readFields(")]
    missing = sorted(t for t in used if t != "text" and f'"{t}"' not in body)
    assert not missing, f"the panel cannot draw these declared field types: {missing}"
