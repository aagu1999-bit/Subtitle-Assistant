"""Animations from a description: the scene format, its renderer and the route."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

BURNER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BURNER))

import motion  # noqa: E402

FFMPEG = shutil.which("ffmpeg")


def _px(img, x, y):
    return img.getpixel((int(x), int(y)))


def test_the_example_scenes_are_valid_and_draw():
    for ex in (motion.EXAMPLE, motion.EXAMPLE_BAR):
        spec = motion.normalize(ex)
        img = motion.frame_at(spec, spec["duration"] * 0.6, (500, 160))
        assert img.getchannel("A").getextrema()[1] > 200


def test_children_are_placed_relative_to_their_parent():
    spec = motion.normalize({"size": [100, 100], "duration": 2, "layers": [
        {"id": "box", "type": "rect", "x": 30, "y": 50, "w": 20, "h": 20, "fill": "#FF0000",
         "keys": [{"t": 0, "x": 30}, {"t": 1, "x": 70, "ease": "linear"}]},
        {"id": "dot", "type": "circle", "parent": "box", "x": 0, "y": 0, "r": 4, "fill": "#00FF00"},
    ]})
    early = motion.frame_at(spec, 0.0, (100, 100))
    late = motion.frame_at(spec, 1.2, (100, 100))
    assert _px(early, 30, 50)[:3] == (0, 255, 0), "child is not centred on its parent"
    assert _px(late, 70, 50)[:3] == (0, 255, 0), "child did not move with its parent"


def test_a_left_anchored_bar_grows_to_the_right():
    spec = motion.normalize({"size": [100, 20], "duration": 2, "layers": [
        {"id": "bar", "type": "rect", "anchor": "left", "x": 10, "y": 10, "w": 2, "h": 10,
         "fill": "#FFFFFF", "keys": [{"t": 0, "w": 2}, {"t": 1, "w": 80, "ease": "linear"}]},
    ]})
    img = motion.frame_at(spec, 1.2, (100, 20))
    assert _px(img, 12, 10)[3] > 200 and _px(img, 85, 10)[3] > 200
    assert _px(img, 5, 10)[3] == 0, "a left-anchored bar must not grow leftwards"


def test_text_on_a_shape_is_shrunk_to_fit_inside_it():
    spec = motion.normalize({"size": [400, 100], "duration": 2, "layers": [
        {"id": "pill", "type": "rect", "x": 200, "y": 50, "w": 120, "h": 50, "radius": 25,
         "fill": "#3A3A3A"},
        {"id": "label", "type": "text", "parent": "pill", "x": 0, "y": 0, "size": 40,
         "text": "SUBSCRIBED", "color": "#FFFFFF"},
    ]})
    img = motion.frame_at(spec, 1.0, (400, 100))
    white = [x for x in range(400) if img.getpixel((x, 50))[:3] == (255, 255, 255)
             or (img.getpixel((x, 50))[0] > 200 and img.getpixel((x, 50))[3] > 200)]
    assert white and min(white) >= 140 and max(white) <= 260, "label spills off its pill"


def test_empty_space_is_cropped_so_the_graphic_fills_its_slot():
    spec = motion.normalize({"size": [1000, 400], "duration": 2, "width": 0.9, "layers": [
        {"id": "btn", "type": "rect", "x": 300, "y": 200, "w": 200, "h": 80, "fill": "#FF0000",
         "keys": [{"t": 0, "scale": 0.5}, {"t": 0.5, "scale": 1}]},
        {"id": "mouse", "type": "cursor", "x": 1100, "y": 500, "size": 60,
         "keys": [{"t": 0, "x": 1100}, {"t": 1, "x": 300, "y": 200}]},
    ]})
    fit = motion.fit_to_content(spec)
    w, h = fit["size"]
    assert 200 <= w <= 240 and 80 <= h <= 110, fit["size"]
    img = motion.frame_at(fit, 1.0, (220, int(220 * h / w)))
    assert img.getpixel((40, int(110 * h / w)))[:3] == (255, 0, 0), "button not centred after crop"


def test_counting_text_and_colour_keys_animate():
    spec = motion.normalize({"size": [200, 100], "duration": 2, "layers": [
        {"id": "n", "type": "text", "x": 100, "y": 50, "size": 40, "text": "",
         "count": {"from": 0, "to": 1000, "t0": 0, "t1": 1}},
        {"id": "c", "type": "circle", "x": 20, "y": 20, "r": 8, "fill": "#FF0000",
         "keys": [{"t": 0, "fill": "#FF0000"}, {"t": 1, "fill": "#0000FF", "ease": "linear"}]},
    ]})
    a = motion.frame_at(spec, 0.05, (200, 100))
    b = motion.frame_at(spec, 1.5, (200, 100))
    assert a.crop((40, 20, 160, 80)).tobytes() != b.crop((40, 20, 160, 80)).tobytes()
    assert _px(a, 20, 20)[0] > 200 and _px(b, 20, 20)[2] > 200


def test_model_output_is_clamped_not_trusted():
    spec = motion.normalize({
        "duration": 999, "size": ["x", -5],
        "layers": [{"type": "script", "code": "import os"}] + [
            {"type": "rect", "w": 1e9, "fill": "red", "keys": [{"t": -4, "x": "nan"}]}] * 200,
    })
    assert spec["duration"] == 12.0
    assert len(spec["layers"]) <= motion.MAX_LAYERS
    assert all(l["type"] == "rect" for l in spec["layers"])
    assert spec["layers"][0]["fill"] == "#FFFFFF"
    with pytest.raises(ValueError):
        motion.normalize({"layers": [{"type": "nope"}]})


def test_every_icon_draws():
    for name in motion.ICONS:
        img = motion._icon(name, 40, (255, 255, 255, 255))
        assert img.getchannel("A").getextrema()[1] > 100, name


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg not on PATH")
def test_render_is_cached(tmp_path):
    spec = motion.normalize(motion.EXAMPLE_BAR)
    spec["duration"] = 1.0
    p1, cached1 = motion.render_cached(spec, (200, 44), 12, tmp_path, ffmpeg=FFMPEG)
    p2, cached2 = motion.render_cached(spec, (200, 44), 12, tmp_path, ffmpeg=FFMPEG)
    assert p1 == p2 and p1.exists() and not cached1 and cached2


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg not on PATH")
def test_the_coeditor_makes_any_animation(app_mod, temp_db, monkeypatch):
    calls = []

    def fake(prompt):
        calls.append(prompt)
        if "motion designer" in prompt:
            spec = dict(motion.EXAMPLE_BAR)
            spec["duration"] = 1.0
            return spec
        return {"ops": [{"op": "add_animation", "description": "a loading bar", "start": 3}],
                "message": "Added."}

    monkeypatch.setattr(app_mod, "_gemini_generate_clip_suggestions", fake)
    monkeypatch.setattr(app_mod, "MOTION_REVIEW", False)
    monkeypatch.setattr(app_mod, "FFMPEG", FFMPEG)
    tl = {"canvas": "9x16", "fps": 12, "style": {},
          "tracks": {"main": [], "overlay": [], "text": [], "music": [], "effects": []}}
    out = app_mod.app.test_client().post("/co-editor", json={
        "prompt": "make a loading bar animation", "timeline": tl}).get_json()
    assert [o["op"] for o in out["ops"]] == ["add_animation"]
    clip = out["ops"][0]["clip"]
    assert clip["device"]["kind"] == "animation" and clip["start"] == 3
    assert (app_mod.ASSET_DIR / f"{clip['asset_id']}.webm").exists()
    assert "ANY OTHER ANIMATION" in calls[0]


def test_image_layers_draw_a_real_picture_and_never_take_a_path_from_the_model(tmp_path):
    from PIL import Image
    pic = tmp_path / "p.png"
    Image.new("RGB", (40, 40), (0, 200, 0)).save(pic)
    spec = motion.normalize({"size": [100, 100], "duration": 2, "layers": [
        {"id": "img", "type": "image", "photo": "dog", "file": "/etc/passwd",
         "x": 50, "y": 50, "w": 60, "h": 60, "shape": "circle"},
    ]})
    assert "file" not in spec["layers"][0], "a path from the model reached the renderer"
    assert motion.frame_at(spec, 1.0, (100, 100)).getchannel("A").getextrema()[1] == 0
    spec["layers"][0]["file"] = str(pic)
    img = motion.frame_at(spec, 1.0, (100, 100))
    assert img.getpixel((50, 50))[:3] == (0, 200, 0)
    assert img.getpixel((22, 22))[3] < 40, "circle mask not applied"


def test_pointer_clicks_get_click_sounds_unless_sounds_are_given():
    auto = motion.normalize(motion.EXAMPLE)
    assert auto["sounds"] == [{"t": 1.6, "name": "click"}]
    own = motion.normalize({**motion.EXAMPLE, "sounds": [{"t": 2.0, "name": "ding"},
                                                         {"t": 1, "name": "airhorn"}]})
    assert own["sounds"] == [{"t": 2.0, "name": "ding"}]


def test_sound_rules(app_mod):
    assert set(motion.SOUNDS) == set(app_mod.SFX_LIBRARY)
    hits = app_mod._tl_sound_hits([
        {"start": 1, "out": 3, "asset_id": "photo"},                       # B-roll: silent
        {"start": 2, "out": 3, "device": {"kind": "venn"}},               # graphic: default
        {"start": 4, "out": 3, "device": {"kind": "venn"}, "sfx": "none"},
        {"start": 5, "out": 3, "asset_id": "photo", "sfx": "whoosh"},     # chosen
        {"start": 6, "in": 0, "out": 3, "device": {"kind": "animation",
                                                    "spec": {"sounds": [{"t": 1.6, "name": "click"}]}}},
    ], [{"type": "punch_zoom", "start": 7}, {"type": "punch_zoom", "start": 8, "sfx": "thud"}],
        "pop")
    assert hits == [(2.0, "pop"), (5.0, "whoosh"), (7.6, "click"), (8.0, "thud")]
    assert app_mod._tl_sound_hits([{"start": 2, "device": {"kind": "venn"}}], [], "none") == []


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg not on PATH")
def test_sounds_mix_under_loud_speech_without_clipping(app_mod, tmp_path, monkeypatch):
    import json as _json
    import subprocess
    monkeypatch.setattr(app_mod, "FFMPEG", FFMPEG)
    base = tmp_path / "base.mp4"
    subprocess.run([FFMPEG, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=160x90:d=3",
                    "-f", "lavfi", "-i", "sine=frequency=220:d=3,volume=0.95",
                    "-c:v", "libx264", "-c:a", "aac", "-shortest", str(base)], check=True)
    out = tmp_path / "out.mp4"
    app_mod._tl_mix_overlay_sfx(base, [{"start": 1.0, "device": {"kind": "venn"}},
                                       {"start": 1.0, "sfx": "thud"}], [], out, "pop")
    r = subprocess.run([FFMPEG, "-v", "info", "-i", str(out), "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    peak = float(r.split("max_volume:")[1].split("dB")[0])
    assert peak <= -0.5, f"mix clips at {peak} dB"
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(out)],
                           capture_output=True, text=True).stdout
    kinds = {s["codec_type"] for s in _json.loads(probe)["streams"]}
    assert kinds == {"video", "audio"}


def _carousel(by=-120, hold=0.3):
    orb = lambda ph: {"cx": 500, "cy": 170, "rx": 330, "ry": 70, "phase": ph, "depth": 0.45,
                      "steps": {"by": by, "move": 1.0, "hold": hold, "start": 0.4}}
    return motion.normalize({"duration": 5, "size": [1000, 340], "layers": [
        {"id": "sq", "type": "rect", "w": 150, "h": 150, "fill": "#FFD60A", "orbit": orb(0)},
        {"id": "tri", "type": "poly", "sides": 3, "r": 95, "fill": "#00E5FF", "orbit": orb(120)},
        {"id": "ci", "type": "circle", "r": 80, "fill": "#FF3B6B", "orbit": orb(240)},
    ]})


def test_an_orbit_carousel_turns_each_item_into_the_next_ones_place_and_holds():
    spec = _carousel()
    draw = motion.painter(spec, 1000, 340)
    memo_at = lambda t: {l["id"]: motion.state_at(l, t)["angle"] for l in spec["layers"]}

    def slot(t):
        out = {}
        for l in spec["layers"]:
            out[l["id"]] = round((l["orbit"]["phase"] + motion.state_at(l, t)["angle"]) % 360)
        return out

    assert slot(0.4) == {"sq": 0, "tri": 120, "ci": 240}
    # The square moves to where the circle was, the circle to the triangle's
    # place and the triangle to the front.
    assert slot(1.4) == {"sq": 240, "tri": 0, "ci": 120}
    assert slot(1.7) == slot(1.4), "the front item should rest for the hold"
    mid = slot(0.9)
    assert all(v % 120 for v in mid.values()), "items should be between places mid-turn"
    assert memo_at(5.0)["sq"] < memo_at(1.4)["sq"]

    frame = Image.new("RGBA", (1000, 340), (0, 0, 0, 0))
    draw(frame, 0.4)
    # The front square is drawn largest and at the bottom of the oval.
    assert _px(frame, 500, 240)[:3] == (255, 214, 10)
    assert _px(frame, 500, 170 - 70)[3] == 0


def test_the_front_orbit_item_is_drawn_on_top():
    spec = motion.normalize({"duration": 2, "size": [400, 200], "layers": [
        {"id": "front", "type": "rect", "w": 120, "h": 120, "fill": "#FF0000",
         "orbit": {"cx": 200, "cy": 100, "rx": 10, "ry": 10, "phase": 0}},
        {"id": "back", "type": "rect", "w": 120, "h": 120, "fill": "#0000FF",
         "orbit": {"cx": 200, "cy": 100, "rx": 10, "ry": 10, "phase": 180, "depth": 0}},
    ]})
    img = motion.frame_at(spec, 0.5, (400, 200))
    assert _px(img, 200, 100)[:3] == (255, 0, 0)


def test_orbits_survive_cropping():
    spec = motion.fit_to_content(_carousel())
    o = spec["layers"][0]["orbit"]
    w, h = spec["size"]
    assert w < 1000 and 0 < o["cx"] < w and 0 < o["cy"] < h


def test_a_triangle_polygon_points_up():
    spec = motion.normalize({"duration": 1, "size": [200, 200], "layers": [
        {"id": "t", "type": "poly", "sides": 3, "r": 90, "x": 100, "y": 100, "fill": "#00FF00"}]})
    img = motion.frame_at(spec, 0.5, (200, 200))
    assert _px(img, 100, 25)[3] > 0 and _px(img, 30, 25)[3] == 0
    assert _px(img, 40, 140)[3] > 0


def test_a_mistyped_photo_id_finds_the_users_photo_not_a_stock_search(app_mod, monkeypatch):
    real = "091eff0cee0645717898686e868a4e13"
    monkeypatch.setattr(app_mod, "_co_editor_asset_choices",
                        lambda: [{"asset_id": real, "name": "beach.jpg"}])
    monkeypatch.setattr(app_mod, "_fetch_broll_image_for_keyword",
                        lambda *a: pytest.fail("searched stock photos for an id"))
    monkeypatch.setattr(app_mod, "_broll_any_photo_provider", lambda: True)
    assert app_mod._resolve_photo_source(real[:-1] + "ee") == (real, "")
    aid, why = app_mod._resolve_photo_source("ffffffffffffffffffffffffffffffff")
    assert aid is None and why


def test_slow_coeditor_turns_run_in_the_background(app_mod, temp_db, monkeypatch):
    import threading
    import time as _t
    gate = threading.Event()

    def fake(prompt):
        gate.wait(5)
        return {"ops": [], "message": "Done thinking."}

    monkeypatch.setattr(app_mod, "_gemini_generate_clip_suggestions", fake)
    tl = {"canvas": "9x16", "tracks": {"main": [], "overlay": [], "text": [], "music": [], "effects": []}}
    c = app_mod.app.test_client()
    first = c.post("/co-editor", json={"prompt": "hello", "timeline": tl, "async": True}).get_json()
    token = first["pending"]
    assert c.get(f"/co-editor/result/{token}").get_json() == {"pending": token}
    gate.set()
    for _ in range(100):
        out = c.get(f"/co-editor/result/{token}").get_json()
        if "pending" not in out:
            break
        _t.sleep(0.05)
    assert out["message"] == "Done thinking."
    assert c.get(f"/co-editor/result/{token}").status_code == 404


def test_rotating_carousel_requests_are_sent_to_remotion(app_mod):
    assert app_mod._wants_remotion_orbit(
        "a mini carousel of a square a triangle and a circle rotating above the speakers")
    assert app_mod._wants_remotion_orbit("trade places around an oval")
    assert not app_mod._wants_remotion_orbit("a YouTube subscribe button")
    assert app_mod._orbit_hold("the front one rests 0.3 seconds") == 0.3
    assert app_mod._orbit_photo_queries(
        "rotating carousel of three photos of bali beaches")[0] == ["bali beaches"]
    assert app_mod._orbit_photo_queries("rotating square triangle circle")[0] == []
    assert app_mod._wants_remotion_orbit("replace the shapes with three photos of beaches in bali")


def test_a_planned_beat_does_not_invent_a_motion_scene(app_mod, monkeypatch):
    monkeypatch.setattr(app_mod, "_design_animation", lambda *a: pytest.fail("motion.py should not run"))
    with pytest.raises(RuntimeError, match="no wired look"):
        app_mod._make_animation("a loading bar filling up", {"canvas": "9x16"}, 3, freehand=False)


def test_make_animation_uses_remotion_for_an_orbit(app_mod, monkeypatch):
    seen = {}

    def fake(desc, tl, dur, photos=None):
        seen["desc"] = desc
        seen["photos"] = photos
        return {"asset_id": "r1", "duration": 5, "box": {"x": 0, "y": 0.06, "w": 0.9, "h": 0.2},
                "device": {"kind": "animation", "engine": "remotion"}}

    monkeypatch.setattr(app_mod, "_make_remotion_orbit", fake)
    monkeypatch.setattr(app_mod, "_design_animation", lambda *a: pytest.fail("motion.py should not run"))
    out = app_mod._make_animation("rotating carousel of shapes above the heads", {"canvas": "9x16"}, 5)
    assert out["device"]["engine"] == "remotion" and seen["desc"].startswith("rotating")


def test_remotion_render_route_places_an_overlay(app_mod, temp_db, monkeypatch):
    monkeypatch.setattr(app_mod, "_make_remotion_orbit", lambda desc, tl, dur, photos=None: {
        "asset_id": "r1", "kind": "video", "duration": 5.0,
        "box": {"x": 0.04, "y": 0.06, "w": 0.92, "h": 0.2, "px_w": 100, "px_h": 40},
        "device": {"kind": "animation", "engine": "remotion", "description": desc},
    })
    d = app_mod.app.test_client().post("/remotion/render", json={
        "description": "rotating carousel", "start": 5, "duration": 5}).get_json()
    assert d["clip"]["start"] == 5 and d["clip"]["device"]["engine"] == "remotion"


def test_photo_orbit_does_not_silently_become_shapes(app_mod, tmp_path, monkeypatch):
    from PIL import Image
    pics = []
    for i, c in enumerate([(20, 80, 180), (200, 140, 40), (40, 160, 90)]):
        p = tmp_path / f"b{i}.jpg"
        Image.new("RGB", (32, 32), c).save(p)
        pics.append(p)

    monkeypatch.setattr(app_mod, "_resolve_photo_source", lambda q: (None, "no stock"))
    monkeypatch.setattr(app_mod, "_gemini_image_ready", lambda: True)

    n = {"i": 0}

    def gen(prompt, stem):
        p = pics[n["i"] % 3]
        n["i"] += 1
        return p

    monkeypatch.setattr(app_mod, "gemini_image", gen)
    monkeypatch.setattr(app_mod, "REMOTION_DIR", tmp_path)
    items, misses = app_mod._remotion_stage_photos(["bali beach"], want=3)
    assert not misses
    assert [it["kind"] for it in items] == ["image", "image", "image"]
    assert {it["src"] for it in items}  # copied into public/
    # Asking for photos must not fall back to the square/triangle/circle.
    monkeypatch.setattr(app_mod, "_remotion_stage_photos", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no photos")))
    monkeypatch.setattr(app_mod, "_design_animation", lambda *a: pytest.fail("motion.py must not swallow a photo carousel"))
    with pytest.raises(RuntimeError, match="no photos"):
        app_mod._make_animation("replace the shapes with photos of bali beaches", {"canvas": "9x16"}, 5)


def test_wired_remotion_looks_match_their_phrases(app_mod):
    cases = {
        "a YouTube subscribe button": "YoutubeSubscribeNudge",
        "hit the bell": "YoutubeSubscribeNudge",
        "number counter to 24813": "NumberCounter",
        "a counter that goes to 10000": "NumberCounter",
        "vertical bar chart of views": "VerticalBarChart",
        "a line chart of the trend": "LineChart",
        "name lower third": "NameLowerThird",
        "word highlight captions": "WordHighlightCaptions",
        "popping word captions": "PoppingWordCaptions",
        "polaroid pictures of the trip": "PolaroidPictures",
        "on-screen messages look": "OnScreenMessages",
        'split text "WATCH THIS"': "SplitText",
        "youtube comment highlight": "YoutubeCommentHighlight",
        'blur text "HELLO"': "BlurText",
        "count up to 5000": "CountUp",
        "typewriter title": "TextType",
        "glitch text": "GlitchText",
        "rotating text": "RotatingText",
        "profile card": "ProfileCard",
        "circular carousel of cards": "CircularCarousel",
        "holo card": "HoloCard",
        "aurora background": "Aurora",
        "liquid chrome": "LiquidChrome",
        "looks like this": "LooksLikeThis",
        "screenshot tour": "ScreenshotTour",
    }
    assert app_mod._match_hyperframes_recipe("kinetic slam captions")["id"] == "CaptionKineticSlam"
    assert app_mod._match_hyperframes_recipe("pill karaoke")["id"] == "CaptionPillKaraoke"
    assert app_mod._match_hyperframes_recipe("glitch rgb caption")["id"] == "CaptionGlitchRgb"
    assert app_mod._match_hyperframes_recipe("clip wipe captions")["id"] == "CaptionClipWipe"
    assert app_mod._match_hyperframes_recipe("instagram follow")["id"] == "InstagramFollow"
    assert app_mod._match_hyperframes_recipe("soft pill lower third")["id"] == "LtSoftPill"
    assert app_mod._match_hyperframes_recipe("glitch text") is None
    assert app_mod._match_named_look("youtube lower third")[0] == "hyperframes"
    assert app_mod._match_named_look("name lower third")[0] == "remotion"
    for desc, cid in cases.items():
        rec = app_mod._match_remotion_recipe(desc)
        assert rec and rec["id"] == cid, desc
    assert app_mod._match_remotion_recipe("rotating carousel of shapes") is None
    assert app_mod._match_remotion_recipe("an encounter with a client") is None
    box = app_mod._remotion_overlay_box("9x16", "full")
    assert box["w"] == 1 and box["h"] == 1 and box["px_w"] == 1080


def test_make_animation_uses_remotion_for_a_wired_look(app_mod, monkeypatch):
    seen = {}

    def fake(rec, desc, tl, dur, content=None):
        seen["id"] = rec["id"]
        return {"asset_id": "r1", "duration": 4, "box": {"x": 0, "y": 0, "w": 1, "h": 1},
                "device": {"kind": "animation", "engine": "remotion", "composition": rec["id"]}}

    monkeypatch.setattr(app_mod, "_make_remotion_look", fake)
    monkeypatch.setattr(app_mod, "_design_animation", lambda *a: pytest.fail("motion.py should not run"))
    out = app_mod._make_animation("YouTube subscribe nudge on the end card", {"canvas": "9x16"}, 4)
    assert seen["id"] == "YoutubeSubscribeNudge" and out["device"]["engine"] == "remotion"


def test_split_text_passes_quoted_words(app_mod, monkeypatch, tmp_path):
    seen = {}

    def fake(comp, props, out, slow=False):
        seen["comp"] = comp
        seen["props"] = props
        out.write_bytes(b"webm" + b"\0" * 400)

    monkeypatch.setattr(app_mod, "_render_remotion_webm", fake)
    monkeypatch.setattr(app_mod, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "ASSET_DIR", tmp_path)
    rec = app_mod._match_remotion_recipe('split text "WATCH THIS"')
    out = app_mod._make_remotion_look(rec, 'split text "WATCH THIS"', {"canvas": "9x16"}, 3)
    assert seen["comp"] == "SplitText" and seen["props"]["text"] == "WATCH THIS"
    assert seen["props"]["duration"] == 3 and out["box"]["w"] == 1


def test_gemini_json_with_quotes_in_the_message_is_salvaged(app_mod):
    broken = (
        '{\n"ops": [],\n"message": "I can help. Captions and "looks like this" '
        'and screenshot tour.\n"\n}'
    )
    out = app_mod._loads_model_json(broken)
    assert out["ops"] == []
    assert "looks like this" in out["message"] and "screenshot tour" in out["message"]


def test_the_prompt_names_wired_remotion_looks(app_mod, temp_db, monkeypatch):
    seen = {}
    monkeypatch.setattr(
        app_mod, "_gemini_generate_clip_suggestions",
        lambda p: (seen.setdefault("p", p), {"ops": []})[1])
    tl = {"canvas": "9x16", "tracks": {"main": [], "overlay": [], "text": [], "music": [], "effects": []}}
    app_mod.app.test_client().post("/co-editor", json={
        "prompt": "what animations can you make", "timeline": tl})
    p = seen["p"]
    assert "YouTube subscribe nudge" in p
    assert "number counter" in p and "split text" in p
    assert "blur text" in p and "aurora background" in p
    assert "looks like this" in p and "screenshot tour" in p
    assert "WIRED REMOTION LOOKS" in p
    assert "kinetic slam" in p and "HYPERFRAMES LOOKS" in p
    assert "clip wipe" in p and "instagram follow" in p
    assert "soft pill lower third" in p and "handwritten title" in p
    assert "TALKING-HEAD EFFECTS LOOK BOOK" in p
    assert "backdrop word" in p and "lean in" in p


def test_capability_lists_hyperframes_overlays(app_mod):
    msg = app_mod._co_editor_capability_message().lower()
    assert "hyperframes" in msg
    assert "kinetic slam" in msg and "instagram follow" in msg
    assert "backdrop word" in msg and "lean in" in msg
    assert "rewrite transcript words" in msg
    assert "replace_words" in "\n".join(app_mod.CO_EDITOR_OP_EXAMPLES)


def test_effects_lookbook_wires_a_shortlist(app_mod):
    import motion as motion_mod
    assert app_mod._match_effects_look("backdrop word")["id"] == "backdrop-word"
    assert app_mod._match_effects_look("kill the lights")["id"] == "spotlight"
    assert app_mod._match_named_look("lean in") == (
        "effects", app_mod._match_effects_look("lean in"))
    assert app_mod._match_named_look("orbit around me")[0] == "effects"
    assert app_mod._match_named_look("rotating carousel of shapes")[0] is None
    spec = motion_mod.normalize(app_mod._effects_motion_spec(
        app_mod._match_effects_look('backdrop word "GO"'),
        'backdrop word "GO"', 2.5))
    assert any(l.get("text") == "GO" for l in spec["layers"])
    op, note = app_mod._resolve_add_animation(
        {"description": "lean in", "start": 4.2}, {"canvas": "9x16"})
    assert note == "" and op["op"] == "add_effect" and op["type"] == "punch_zoom"
    assert "lean in" in app_mod._effects_lookbook_prompt()
    assert len(app_mod._effects_lookbook()) == 51


def test_slash_looks_bypass_gemini(app_mod, temp_db, monkeypatch):
    monkeypatch.setattr(
        app_mod, "_gemini_generate_clip_suggestions",
        lambda p: pytest.fail("slash looks must not ask Gemini"))
    monkeypatch.setattr(
        app_mod, "_make_animation",
        lambda desc, tl, dur, photos=None, content=None: {
            "asset_id": "e1", "duration": 2.5,
            "box": {"x": 0, "y": 0, "w": 1, "h": 1},
            "behind": True, "device": {"kind": "animation"},
        })
    tl = {"canvas": "9x16", "tracks": {
        "main": [{"id": "m1", "in": 0, "out": 8}],
        "overlay": [], "text": [], "music": [], "effects": []}}
    c = app_mod.app.test_client()
    cat = c.get("/co-editor/looks").get_json()
    ids = {g["id"] for g in cat["groups"]}
    # "captions" joined these when remocn's 31 caption styles landed. Still
    # an exact set: a group quietly disappearing is the thing worth catching.
    assert ids == {"effects", "hyperframes", "remotion", "captions",
                   "effects-ref"}
    lean_item = next(it for it in cat["groups"][0]["items"] if it["slash"] == "lean-in")
    assert lean_item["blurb"] and lean_item["engine"] == "effects"
    wired = sum(len(g["items"]) for g in cat["groups"] if g["id"] != "effects-ref")
    assert wired > 10
    png = c.get("/co-editor/looks/preview.png?engine=remotion&id=NumberCounter")
    assert png.status_code == 200 and png.data.startswith(b"\x89PNG")
    still = c.get("/co-editor/looks/preview.png?engine=effects&id=backdrop-word")
    assert still.status_code == 200 and still.data.startswith(b"\x89PNG")
    lean = c.post("/co-editor", json={"prompt": "/lean-in", "timeline": tl}).get_json()
    assert lean["ops"][0]["op"] == "add_effect" and lean["ops"][0]["type"] == "punch_zoom"
    word = c.post("/co-editor", json={
        "prompt": "/backdrop-word GO", "timeline": tl}).get_json()
    assert word["ops"][0]["op"] == "add_animation"
    orbit = app_mod._parse_slash_look("/effects orbit")
    assert orbit["kind"] == "look" and orbit["rec"]["id"] == "orbit"
    miss = c.post("/co-editor", json={
        "prompt": "/glass-widgets", "timeline": tl}).get_json()
    assert miss["ops"] == [] and "not wired" in miss["message"].lower()


def test_make_animation_uses_hyperframes_for_slam_captions(app_mod, monkeypatch):
    seen = {}

    def fake(rec, desc, tl, dur, content=None):
        seen["id"] = rec["id"]
        return {"asset_id": "h1", "duration": 8, "box": {"x": 0, "y": 0.34, "w": 1, "h": 0.32},
                "device": {"kind": "animation", "engine": "hyperframes", "composition": rec["id"]}}

    monkeypatch.setattr(app_mod, "_make_hyperframes_look", fake)
    monkeypatch.setattr(app_mod, "_design_animation", lambda *a: pytest.fail("motion.py should not run"))
    out = app_mod._make_animation("kinetic slam over the talking head", {"canvas": "9x16"}, 8)
    assert seen["id"] == "CaptionKineticSlam" and out["device"]["engine"] == "hyperframes"


def test_screenshot_tours_do_not_require_photos(app_mod):
    assert app_mod._shot_queries("screenshot tour") == []
    assert app_mod._shot_queries("looks like this") == []
    rec = app_mod._match_remotion_recipe("looks like this")
    props = app_mod._remotion_look_props(rec, "looks like this")
    assert props["caption"] == "looks like this" and props["items"] == []


def test_bits_backgrounds_sit_behind(app_mod):
    rec = app_mod._match_remotion_recipe("aurora background")
    assert rec["id"] == "Aurora" and rec.get("behind")
    clip = app_mod._device_overlay_clip({
        "asset_id": "a", "duration": 5, "box": {"x": 0, "y": 0, "w": 1, "h": 1},
        "device": {}, "behind": True,
    }, 0)
    assert clip["behind"] is True


# --- the ring takes your pictures, in the shapes' places ------------------
# "head orbit with 3 bank logos at the 7 second mark" used to return a yellow
# square, a cyan triangle and a pink circle. Four separate things stood in
# the way, and each one has a test here.

def _orbit_pics(tmp_path, n=3):
    """n distinct little JPEGs, as if they were uploaded logo files."""
    from PIL import Image
    out = []
    for i, c in enumerate([(20, 80, 180), (200, 140, 40), (40, 160, 90),
                           (160, 40, 160), (90, 90, 90), (10, 10, 10)][:n]):
        p = tmp_path / f"logo{i}.png"
        Image.new("RGB", (40, 24), c).save(p)   # wide, like a real wordmark
        out.append(p)
    return out


@pytest.fixture
def staged_orbit(app_mod, tmp_path, monkeypatch):
    """Resolve each ref to its own file; never search, never generate."""
    pics = _orbit_pics(tmp_path, 6)
    byref = {}

    def resolve(ref):
        if ref not in byref:
            if len(byref) >= len(pics):
                return None, "nothing left"
            byref[ref] = pics[len(byref)]
        return f"id-{ref}", ""

    monkeypatch.setattr(app_mod, "_resolve_photo_source", resolve)
    monkeypatch.setattr(app_mod, "_find_asset_path",
                        lambda aid: byref.get(str(aid)[3:]))
    monkeypatch.setattr(app_mod, "REMOTION_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "gemini_image",
                        lambda *a, **k: pytest.fail("generated a picture"))
    return byref


def test_the_word_logos_opens_the_picture_door(app_mod):
    """The gate was photo/image/picture/pic only, so "3 bank logos" missed it
    and the orbit answered with shapes -- which reads as being ignored."""
    for ask in ("head orbit with 3 bank logos",
                "orbit the barclays logo and the chase logo",
                "rotating carousel of album covers",
                "orbit these icons"):
        assert app_mod._orbit_photo_queries(ask)[0], ask
    # Still shapes when no picture is asked for at all.
    assert app_mod._orbit_photo_queries("head orbit")[0] == []


def test_the_count_is_read_not_deleted(app_mod):
    """The subject strip removed "three" and "3", and then three queries were
    built regardless -- so five came out as three with no complaint."""
    assert app_mod._orbit_item_count("head orbit five logos") == 5
    assert app_mod._orbit_item_count("orbit 6 photos of bali") == 6
    assert app_mod._orbit_item_count("orbit two brand marks") == 2
    assert app_mod._orbit_photo_queries("head orbit four logos")[1] == 4


def test_a_duration_is_not_mistaken_for_a_count(app_mod):
    """"at 7 seconds" rides along in the same description, and the number is
    on the LEFT of the picture word, where a count would be. Reading it as
    one asked for seven logos."""
    assert app_mod._orbit_item_count("at 7 seconds, orbit bank logos") == 3
    assert app_mod._orbit_item_count("orbit for 5 seconds") == 3
    assert app_mod._orbit_item_count("orbit 4 sec of logos") == 3
    # The real count still reads, through the same sentence shape.
    assert app_mod._orbit_item_count(
        "head orbit with 3 bank logos at the 7 second mark") == 3
    assert app_mod._orbit_item_count("at 7 seconds, orbit 3 bank logos") == 3


def test_the_word_mark_does_not_ask_for_pictures(app_mod):
    """"at the 7 second mark" is the commonest way to say WHEN. Counting
    "mark" as a picture word turned every timed request into a picture ring,
    and dressed a plain photo orbit in a white logo plate."""
    assert app_mod._orbit_photo_queries("head orbit at the 7 second mark")[0] == []
    assert not app_mod._orbit_wants_marks("put it at the 7 second mark")
    # "brand" and "logo" still carry the real case.
    assert app_mod._orbit_wants_marks("orbit our brand logos")


def test_the_subject_is_not_the_whole_sentence(app_mod):
    """It used to search for "bank logos sunset" and "bank logos wide" --
    photo-shoot words that find the wrong thing confidently -- and the
    subject itself still carried the word "orbit"."""
    qs, _ = app_mod._orbit_photo_queries(
        "head orbit with 3 bank logos at the 7 second mark")
    assert qs == ["bank"]
    assert not any("sunset" in q or "wide" in q for q in qs)


def test_an_explicit_list_fills_the_shapes_slots(app_mod, staged_orbit, monkeypatch):
    """The ask: the logos take the places the square, triangle and circle
    were in. Three refs, three items, evenly spaced."""
    monkeypatch.setattr(app_mod, "_render_remotion_webm",
                        lambda comp, props, out, **_k: out.write_bytes(b"x" * 400))
    info = app_mod._make_remotion_orbit(
        "head orbit", {"canvas": "9x16"}, 5.0,
        ["chase logo", "barclays logo", "hsbc logo"])
    items = info["device"]["spec"]["props"]["items"]
    assert [it["kind"] for it in items] == ["image"] * 3, "shapes came back"
    assert [it["phase"] for it in items] == [0.0, 120.0, 240.0]
    assert len({it["src"] for it in items}) == 3, "the same picture three times"


def test_the_list_length_is_the_count(app_mod, staged_orbit, monkeypatch):
    """Not three-no-matter-what: _remotion_stage_photos was never passed a
    number, so both call sites left want at its default."""
    monkeypatch.setattr(app_mod, "_render_remotion_webm",
                        lambda comp, props, out, **_k: out.write_bytes(b"x" * 400))
    for refs in (["a", "b"], ["a", "b", "c", "d", "e"]):
        info = app_mod._make_remotion_orbit("head orbit", {}, 5.0, list(refs))
        items = info["device"]["spec"]["props"]["items"]
        assert len(items) == len(refs), f"{len(refs)} asked, {len(items)} placed"
        assert items[0]["phase"] == 0.0
        assert round(items[1]["phase"]) == round(360 / len(refs))


def test_what_was_found_is_placed_and_the_rest_is_named(app_mod, tmp_path,
                                                        monkeypatch):
    """The floor was a hard two. Name three logos, have one land, and the
    whole ring used to be refused -- so one bad spelling cost the other two.
    Place what resolved and say which did not."""
    pics = _orbit_pics(tmp_path, 1)
    monkeypatch.setattr(app_mod, "_resolve_photo_source",
                        lambda q: (("aid", "") if "chase" in q else (None, "not found")))
    monkeypatch.setattr(app_mod, "_find_asset_path", lambda a: pics[0])
    monkeypatch.setattr(app_mod, "REMOTION_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "_render_remotion_webm",
                        lambda comp, props, out, **_k: out.write_bytes(b"x" * 400))
    info = app_mod._make_remotion_orbit(
        "head orbit", {}, 5.0, ["chase logo", "xyzzy logo", "qwop logo"])
    assert len(info["device"]["spec"]["props"]["items"]) == 1
    assert len(info["photo_misses"]) == 2
    # A subject we went LOOKING for still needs two: one lonely stock photo
    # is a miss wearing the answer's clothes.
    with pytest.raises(RuntimeError):
        app_mod._remotion_stage_photos(["bali"], want=3, generate=False)


def test_naming_exactly_one_thing_is_allowed(app_mod, staged_orbit, monkeypatch):
    monkeypatch.setattr(app_mod, "_render_remotion_webm",
                        lambda comp, props, out, **_k: out.write_bytes(b"x" * 400))
    info = app_mod._make_remotion_orbit("head orbit", {}, 5.0, ["chase logo"])
    assert len(info["device"]["spec"]["props"]["items"]) == 1


def test_your_own_upload_reaches_the_ring(app_mod, tmp_path, monkeypatch):
    """The items came from a regex over the prose, so an asset id could never
    get in -- while the failure message said "upload pictures".

    Asserted on the whole route from the op down, because the gap was never
    in the resolver (it always took ids) but in nothing handing it one.
    """
    pics = _orbit_pics(tmp_path, 1)
    real = "091eff0cee0645717898686e868a4e13"
    (tmp_path / f"{real}.png").write_bytes(pics[0].read_bytes())
    monkeypatch.setattr(app_mod, "ASSET_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "_asset_meta_path",
                        lambda a: tmp_path / f"{a}.meta.json")
    monkeypatch.setattr(app_mod, "_find_asset_path",
                        lambda aid: (tmp_path / f"{aid}.png")
                        if (tmp_path / f"{aid}.png").exists() else None)
    monkeypatch.setattr(app_mod, "_broll_any_photo_provider",
                        lambda: pytest.fail("went looking for an id in stock"))
    monkeypatch.setattr(app_mod, "REMOTION_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "_render_remotion_webm",
                        lambda comp, props, out, **_k: out.write_bytes(b"x" * 400))
    info = app_mod._make_remotion_orbit("head orbit", {}, 5.0, [real])
    items = info["device"]["spec"]["props"]["items"]
    assert not info["photo_misses"]
    assert [it["kind"] for it in items] == ["image"], "your own file never arrived"


def test_a_brand_mark_is_never_invented(app_mod, tmp_path, monkeypatch):
    """Gemini asked for a real logo returns a confident fake. Two real marks
    and a named miss beats three plausible forgeries going out as finished."""
    pics = _orbit_pics(tmp_path, 1)
    got = {"n": 0}

    def resolve(ref):
        if "chase" in ref:
            got["n"] += 1
            return "aid", ""
        return None, "no provider configured"

    monkeypatch.setattr(app_mod, "_resolve_photo_source", resolve)
    monkeypatch.setattr(app_mod, "_find_asset_path", lambda a: pics[0])
    monkeypatch.setattr(app_mod, "REMOTION_DIR", tmp_path)
    # Generation has to be POSSIBLE, or "it did not generate" proves nothing.
    monkeypatch.setattr(app_mod, "_gemini_image_ready", lambda: True)
    monkeypatch.setattr(app_mod, "gemini_image",
                        lambda *a, **k: pytest.fail("invented a brand mark"))
    monkeypatch.setattr(app_mod, "_render_remotion_webm",
                        lambda comp, props, out, **_k: out.write_bytes(b"x" * 400))
    info = app_mod._make_remotion_orbit(
        "head orbit", {}, 5.0, ["chase logo", "a bank that does not exist"])
    assert len(info["device"]["spec"]["props"]["items"]) == 1
    assert info["photo_misses"], "the slot was dropped without saying so"
    assert "does not exist" in " ".join(info["photo_misses"])
    # A plain photo request still generates -- that is the right fallback
    # there, and this change must not take it away.
    assert app_mod._orbit_wants_marks("orbit three bank logos")
    assert not app_mod._orbit_wants_marks("orbit three photos of bali")


def test_a_wide_logo_is_not_cropped_square(app_mod, staged_orbit, monkeypatch):
    """The ring draws into a 140px square at objectFit cover, so a wordmark
    lost its own sides. A transparent PNG then needs a plate or it vanishes
    into a dark frame."""
    monkeypatch.setattr(app_mod, "_render_remotion_webm",
                        lambda comp, props, out, **_k: out.write_bytes(b"x" * 400))
    marks = app_mod._make_remotion_orbit(
        "head orbit with these bank logos", {}, 5.0, ["chase logo", "hsbc logo"])
    for it in marks["device"]["spec"]["props"]["items"]:
        assert it["fit"] == "contain"
        assert it["plate"]
    # A photograph is still cover: it is meant to fill the circle.
    photos = app_mod._make_remotion_orbit(
        "head orbit with photos of bali", {}, 5.0, ["bali beach", "bali temple"])
    for it in photos["device"]["spec"]["props"]["items"]:
        assert "fit" not in it and "plate" not in it


def test_named_pictures_never_degrade_to_shapes(app_mod, monkeypatch):
    """The existing rule for a prose request -- "photo carousels must not
    silently become shapes or a slideshow" -- has to cover the explicit list
    too, which is the strongest form of the same ask.

    Also asserts it gives up ONCE. Both guards on this path re-raise, so a
    missing one does not change the answer; what it changes is the ring being
    staged and rendered a second time on the way to the same error.
    """
    tries = {"n": 0}

    def boom(*a, **k):
        tries["n"] += 1
        raise RuntimeError("no pics")

    monkeypatch.setattr(app_mod, "_remotion_stage_photos", boom)
    monkeypatch.setattr(app_mod, "_design_animation",
                        lambda *a: pytest.fail("fell through to motion.py"))
    with pytest.raises(RuntimeError, match="no pics"):
        app_mod._make_animation("head orbit", {"canvas": "9x16"}, 5.0,
                                photos=["chase logo"])
    assert tries["n"] == 1, f"staged the ring {tries['n']}x for one failure"


def test_the_op_carries_the_pictures_and_the_second(app_mod, temp_db, monkeypatch):
    """End of the chain: add_animation -> _make_animation -> the orbit, with
    the start the user named surviving onto the clip."""
    seen = {}

    def fake(desc, tl, dur, photos=None):
        seen["photos"] = photos
        return {"asset_id": "r1", "kind": "video", "duration": 5.0,
                "box": {"x": 0.04, "y": 0.06, "w": 0.92, "h": 0.2,
                        "px_w": 100, "px_h": 40},
                "behind": True, "photo_misses": ["hsbc logo (not found)"],
                "device": {"kind": "animation", "engine": "remotion"}}

    monkeypatch.setattr(app_mod, "_make_remotion_orbit", fake)
    out, note = app_mod._resolve_add_animation(
        {"op": "add_animation", "description": "head orbit",
         "photos": ["chase logo", "barclays logo"], "start": 7.0,
         "duration": 5.0}, {"canvas": "9x16"})
    assert seen["photos"] == ["chase logo", "barclays logo"]
    assert out["clip"]["start"] == 7.0, "the 7 second mark was lost"
    assert out["clip"]["behind"] is True
    assert "hsbc" in note, "a dropped logo has to be said out loud"


def test_the_model_is_told_the_ring_takes_pictures(app_mod):
    """A capability nothing is told about is a capability nobody reaches --
    the failure mode this repo keeps hitting."""
    prompt = app_mod._effects_lookbook_prompt()
    assert "head orbit" in prompt and "photos" in prompt
    assert "asset id" in prompt.lower()
    # In the SAME example, or it does not teach the pairing: add_animation
    # already appears without photos, and add_carousel has photos without
    # add_animation.
    paired = [e for e in app_mod.CO_EDITOR_OP_EXAMPLES
              if '"add_animation"' in e and '"photos"' in e]
    assert paired, "no example shows add_animation carrying photos"
    assert "head orbit" in " ".join(paired)
    # photos is a field on an existing op, not a new op, so the registry's
    # three-way parity (prompt / allowed / client branch) must still hold.
    assert "add_animation" in app_mod._co_editor_op_names()


def test_an_ordinary_photo_orbit_is_byte_identical(app_mod, tmp_path, monkeypatch):
    """The regression guard for every orbit that works today: same request,
    same props, so the cached render is reused rather than redone."""
    pics = _orbit_pics(tmp_path, 3)
    n = {"i": 0}
    monkeypatch.setattr(app_mod, "_resolve_photo_source", lambda q: ("aid", ""))

    def found(_aid):
        p = pics[n["i"] % 3]
        n["i"] += 1
        return p

    monkeypatch.setattr(app_mod, "_find_asset_path", found)
    monkeypatch.setattr(app_mod, "REMOTION_DIR", tmp_path)
    renders = []
    monkeypatch.setattr(app_mod, "_render_remotion_webm",
                        lambda comp, props, out, **_k: (renders.append(props),
                                                      out.write_bytes(b"x" * 400)))
    a = app_mod._make_remotion_orbit("head orbit", {}, 5.0, ["bali", "rome", "oslo"])
    n["i"] = 0
    b = app_mod._make_remotion_orbit("head orbit", {}, 5.0, ["bali", "rome", "oslo"])
    assert a["asset_id"] == b["asset_id"], "the cache key moved"
    assert len(renders) == 1, "rendered the same ring twice"


# --- moving items in the ring --------------------------------------------
# A clip is cut down by ffmpeg BEFORE the browser sees it: trimmed or looped
# to the ring's length, scaled to ~2.5x the 140px tile, silenced. The
# component just draws it. That keeps the decode cheap and means looping
# needs no per-frame logic.

def _tiny_clip(path, seconds=1.0, color="red", size="64x64"):
    import subprocess as sp
    r = sp.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                "-i", f"color=c={color}:s={size}:d={seconds}:r=30",
                "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                "-shortest", str(path)], capture_output=True)
    return path if r.returncode == 0 and path.exists() else None


@pytest.fixture
def clip_assets(app_mod, tmp_path, monkeypatch):
    """Two real one-second clips and a still, resolvable by name."""
    if not FFMPEG:
        pytest.skip("ffmpeg not on PATH")
    files = {}
    for name, col in (("alpha", "red"), ("beta", "blue")):
        p = _tiny_clip(tmp_path / f"{name}.mp4", 1.0, col)
        if p is None:
            pytest.skip("could not build a test clip")
        files[name] = p
    files["still"] = _orbit_pics(tmp_path, 1)[0]
    monkeypatch.setattr(app_mod, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(app_mod, "REMOTION_DIR", tmp_path / "remo")
    monkeypatch.setattr(app_mod, "_resolve_photo_source",
                        lambda q: ((q, "") if q in files else (None, "no such thing")))
    monkeypatch.setattr(app_mod, "_find_asset_path", lambda aid: files.get(aid))
    monkeypatch.setattr(app_mod, "_render_remotion_webm",
                        lambda c, pr, o, **_k: o.write_bytes(b"x" * 400))
    return files


def test_a_clip_becomes_a_moving_item_and_a_still_does_not(app_mod, clip_assets):
    """The staging function used to stamp kind:"image" on everything, so an
    mp4 reached <Img> and drew nothing -- an empty slot still taking up a
    place in the ring, with no error anywhere."""
    items, misses = app_mod._remotion_stage_photos(
        ["alpha", "still", "beta"], want=3, floor=1, generate=False, seconds=2.0)
    assert not misses
    assert [it["kind"] for it in items] == ["video", "image", "video"]
    assert [it["phase"] for it in items] == [0.0, 120.0, 240.0]


def test_without_a_length_everything_is_still(app_mod, clip_assets):
    """seconds=None is every caller but the ring (the screenshot-tour look),
    and they must keep getting stills."""
    items, _ = app_mod._remotion_stage_photos(
        ["alpha", "beta"], want=2, floor=1, generate=False)
    assert [it["kind"] for it in items] == ["image", "image"]


def test_the_clip_is_cut_down_before_the_browser_sees_it(app_mod, clip_assets,
                                                         tmp_path):
    """The cost fix. One tile is 140px; decoding a full-size phone clip for
    it is the whole problem. Also the loop: a 1s clip in a 4s ring has to
    keep moving, not freeze on its last frame.

    Deliberately a 1280x720 source -- a small one would satisfy the width
    assertion with the scaling removed, and prove nothing.
    """
    big = _tiny_clip(tmp_path / "big.mp4", 1.0, "red", size="1280x720")
    if big is None:
        pytest.skip("could not build a test clip")
    out = app_mod._remotion_prepare_clip(big, 4.0)
    assert out is not None and out.exists()
    assert out.stat().st_size < big.stat().st_size * 1.2
    dur = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.strip())
    assert dur == pytest.approx(4.0, abs=0.3), "a 1s clip did not fill a 4s ring"
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,width,height", "-of", "csv=p=0", str(out)],
        capture_output=True, text=True).stdout
    assert "audio" not in probe, "the ring is a silent overlay"
    w = int([l for l in probe.strip().splitlines() if l.startswith("video")][0].split(",")[1])
    assert w <= app_mod.ORBIT_CLIP_PX, f"handed the browser a {w}px wide clip"
    # Same request twice re-uses the prepared file rather than re-encoding.
    again = app_mod._remotion_prepare_clip(big, 4.0)
    assert again == out


def test_a_long_clip_is_trimmed_to_the_ring(app_mod, tmp_path, monkeypatch):
    if not FFMPEG:
        pytest.skip("ffmpeg not on PATH")
    monkeypatch.setattr(app_mod, "CACHE_DIR", tmp_path / "cache")
    long_clip = _tiny_clip(tmp_path / "long.mp4", 8.0, "green")
    if long_clip is None:
        pytest.skip("could not build a test clip")
    out = app_mod._remotion_prepare_clip(long_clip, 3.0)
    dur = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.strip())
    assert dur == pytest.approx(3.0, abs=0.3), "an 8s clip ran past the ring"


def test_only_so_many_moving_items_per_ring(app_mod, tmp_path, monkeypatch):
    """One co-editor turn must not be able to queue a render that outruns
    its own wall clock. Capped, and the cap is SAID -- not applied quietly."""
    if not FFMPEG:
        pytest.skip("ffmpeg not on PATH")
    files = {}
    for i in range(4):
        p = _tiny_clip(tmp_path / f"c{i}.mp4", 0.5, "red")
        if p is None:
            pytest.skip("could not build a test clip")
        files[f"c{i}"] = p
    monkeypatch.setattr(app_mod, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(app_mod, "REMOTION_DIR", tmp_path / "remo")
    monkeypatch.setattr(app_mod, "_resolve_photo_source", lambda q: (q, ""))
    monkeypatch.setattr(app_mod, "_find_asset_path", lambda aid: files.get(aid))
    items, misses = app_mod._remotion_stage_photos(
        list(files), want=4, floor=1, generate=False, seconds=2.0, max_clips=2)
    assert sum(1 for it in items if it["kind"] == "video") == 2
    assert any("moving items per ring" in m for m in misses), "the cap was silent"


def test_a_video_ring_gets_a_longer_render_budget(app_mod, clip_assets, monkeypatch):
    """The two timeouts have to move together: a 240s subprocess kill under
    a 180s frame budget means a slow render dies with no usable error."""
    seen = {}
    monkeypatch.setattr(app_mod, "_render_remotion_webm",
                        lambda c, pr, o, **k: (seen.update(k, items=pr["items"]),
                                               o.write_bytes(b"x" * 400)))
    app_mod._make_remotion_orbit("head orbit", {}, 5.0, ["alpha", "beta"])
    assert seen["slow"] is True, "a ring of clips rendered on the stills budget"
    seen.clear()
    app_mod._make_remotion_orbit("head orbit", {}, 5.0, ["still", "still2"])
    assert not seen.get("slow"), "a ring of stills asked for the slow budget"


def test_the_render_flags_follow_the_budget(app_mod, monkeypatch, tmp_path):
    cmds = []

    class _R:
        returncode = 0
        stderr = stdout = ""

    def fake_run(cmd, **kw):
        cmds.append((cmd, kw.get("timeout")))
        pathlib_out = [c for c in cmd if str(c).endswith(".webm")][0]
        __import__("pathlib").Path(pathlib_out).write_bytes(b"y" * 400)
        return _R()

    monkeypatch.setattr(app_mod, "_remotion_ready", lambda: True)
    monkeypatch.setattr(app_mod, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(app_mod.shutil, "which", lambda n: "/usr/bin/pnpm")
    monkeypatch.setattr(app_mod.subprocess, "run", fake_run)
    app_mod._render_remotion_webm("OrbitCarousel", {"a": 1}, tmp_path / "s.webm")
    app_mod._render_remotion_webm("OrbitCarousel", {"a": 2}, tmp_path / "v.webm",
                                  slow=True)
    (still_cmd, still_wall), (slow_cmd, slow_wall) = cmds
    assert "--timeout=180000" in still_cmd and still_wall == 240
    assert "--timeout=600000" in slow_cmd and slow_wall == 900
    # The frame budget must never exceed the wall clock that kills it.
    for cmd, wall in cmds:
        frame_ms = int([c for c in cmd if c.startswith("--timeout=")][0].split("=")[1])
        assert frame_ms / 1000 <= wall, "the subprocess dies before the frame budget"


def test_clips_are_offered_separately_from_stills(app_mod, tmp_path, monkeypatch):
    """Widening _co_editor_asset_choices would have leaked clips into
    set_background, add_carousel and motion.py's scene brief, all of which
    assume a still. The ring gets its own list."""
    if not FFMPEG:
        pytest.skip("ffmpeg not on PATH")
    monkeypatch.setattr(app_mod, "ASSET_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "_asset_meta_path",
                        lambda a: tmp_path / f"{a}.meta.json")
    _orbit_pics(tmp_path, 1)[0].replace(tmp_path / "aaa.png")
    if _tiny_clip(tmp_path / "bbb.mp4", 0.5) is None:
        pytest.skip("could not build a test clip")
    (tmp_path / "ccc.webm").write_bytes(b"x" * 64)
    (tmp_path / "ccc.meta.json").write_text(
        '{"filename": "Animation: orbit", "source": "device"}', encoding="utf-8")

    stills = {a["asset_id"] for a in app_mod._co_editor_asset_choices()}
    clips = {a["asset_id"] for a in app_mod._co_editor_clip_choices()}
    assert "aaa" in stills and "bbb" not in stills, "a clip leaked into the stills"
    assert "bbb" in clips and "aaa" not in clips
    # Rings this app rendered itself are not the user's footage.
    assert "ccc" not in clips, "offered one of our own animations back"
    assert all(c.get("kind") for c in app_mod._co_editor_clip_choices())


def test_the_model_is_told_clips_are_ring_only(app_mod):
    prompt = app_mod._effects_lookbook_prompt()
    assert "your_clips_for_the_ring" in prompt
    assert "set_background" in prompt, "nothing stops a clip being used as a backdrop"
