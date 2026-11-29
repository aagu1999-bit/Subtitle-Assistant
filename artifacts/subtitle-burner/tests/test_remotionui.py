"""A second library: RemotionUI, alongside remocn.

The screenshots that prompted this were two different sites. remocn.dev
supplied the 31 caption styles and 12 text animations already here;
remotionui.com is a separate library, `npx remotion-ui@latest add ...`,
MIT, registry at github.com/riaz37/remotion-ui.

Vendored from GitHub raw rather than through its CLI, for two reasons:
remotionui.com is refused by this container's egress proxy, and the CLI
posts usage telemetry to it. Same rule as the remocn tree -- the only edit
is rewriting "@/remotion/..." aliases relative.

Two components, and the difference between them is the point:

  search-results-populate   takes a `backgroundColor` prop, so it can be
                            transparent -- a real OVERLAY over the video.
  claude-chat               paints the theme's page colour full frame with
                            no prop to stop it, and scales its own 980x560
                            stage against the composition. Used as written
                            it is a CUTAWAY. The recipe says so, so nobody
                            picks it expecting it over their face.

Not vendored: map-route, which wants maplibre-gl and @turf/turf and fetches
map tiles over the network while rendering -- the same fault removed from
this app twice already.
"""
import ast
import importlib
import sys
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent
REMOTION = BURNER.parent / "remotion-overlays"
VENDOR = REMOTION / "src" / "vendor" / "remotionui"
sys.path.insert(0, str(BURNER))
app = importlib.import_module("app")

RECIPES = {r["id"]: r for r in app.REMOTION_RECIPES}
RUI = [r for r in app.REMOTION_RECIPES if r.get("remotionui")]


# ---- the vendored tree -------------------------------------------------------

def test_the_remotionui_licence_travels_with_the_code():
    lic = (VENDOR / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in lic and "RemotionUI" in lic
    missing = [f.relative_to(VENDOR).as_posix()
               for f in sorted(VENDOR.rglob("*.ts")) + sorted(VENDOR.rglob("*.tsx"))
               if "Vendored from https://github.com/riaz37/remotion-ui (MIT)"
               not in f.read_text(encoding="utf-8")[:1100]]
    assert not missing, "vendored without the notice:\n" + "\n".join(missing)


def test_no_alias_import_survived_the_vendoring():
    """`@/remotion/lib/...` resolves to nothing in this project."""
    bad = []
    for f in list(VENDOR.rglob("*.ts")) + list(VENDOR.rglob("*.tsx")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if 'from "@/' in line:
                bad.append(f"{f.name}: {line.strip()}")
    assert not bad, bad


def test_the_remotionui_tree_adds_no_npm_dependency():
    """It must not drag in maplibre, three or paper-shaders."""
    import json
    import re
    pkg = json.loads((REMOTION / "package.json").read_text(encoding="utf-8"))
    deps = set(pkg.get("dependencies", {})) | set(pkg.get("devDependencies", {}))
    imports = set()
    for f in list(VENDOR.rglob("*.ts")) + list(VENDOR.rglob("*.tsx")):
        for m in re.findall(r'from "([^".][^"]*)"', f.read_text(encoding="utf-8")):
            imports.add("/".join(m.split("/")[:2]) if m.startswith("@") else m.split("/")[0])
    external = {i for i in imports if not i.startswith(".")}
    wanted = external - deps
    assert not wanted, f"the RemotionUI tree wants {wanted}, not in package.json"
    for banned in ("maplibre-gl", "@turf/turf", "three", "@paper-design/shaders-react"):
        assert banned not in external, f"{banned} came in with something"


# XML namespaces are identifiers, not fetches.
SAFE_HOSTS = ("www.w3.org",)


def test_nothing_vendored_fetches_over_the_network_while_rendering():
    """Three separate looks did this before today. It is a test now."""
    import re
    bad = []
    for tree in (VENDOR, REMOTION / "src" / "vendor" / "remocn"):
        for f in list(tree.rglob("*.ts")) + list(tree.rglob("*.tsx")):
            src = f.read_text(encoding="utf-8")
            src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
            src = "\n".join(l for l in src.splitlines() if not l.strip().startswith("//"))
            src = re.sub(r"\{\s*/\*.*?\*/\s*\}", "", src, flags=re.S)
            # ANY http(s) in live code, not just src=/href=. The first
            # version of this only matched attributes, so a tile server URL
            # sitting in a config object -- which is exactly how a map
            # component carries one -- went straight past it.
            for m in re.finditer(r'https?://([^/"\'\s`)]+)', src):
                if m.group(1) in SAFE_HOSTS:
                    continue
                bad.append(f"{f.name}: {m.group(1)}")
    assert not bad, "fetched while rendering:\n" + "\n".join(sorted(set(bad)))


# ---- the two components ------------------------------------------------------

def test_both_are_wired_with_provenance():
    assert len(RUI) == 2
    assert {r["id"] for r in RUI} == {"SearchResults", "ClaudeChat"}
    for r in RUI:
        links = app.remotionui_links(r["remotionui"])
        assert links["install"].startswith("npx remotion-ui@latest add ")
        assert links["docs_verified"] is False, (
            "remotionui.com is blocked here; the docs path was never checked")


def test_the_cutaway_is_labelled_and_the_overlay_is_not():
    """A cutaway hides the video for its length. Picking one by accident is
    the difference between an edit someone chose and one that surprised
    them."""
    assert RECIPES["ClaudeChat"].get("cutaway") is True
    assert not RECIPES["SearchResults"].get("cutaway")


def test_the_overlay_really_is_transparent():
    """Measured: left at its default this component paints the frame
    black. It takes a backgroundColor prop, so the wrapper passes one."""
    src = (REMOTION / "src" / "looks" / "SearchResults.tsx").read_text(encoding="utf-8")
    assert 'backgroundColor="transparent"' in src


def test_each_renders_its_own_composition(monkeypatch):
    seen = []
    monkeypatch.setattr(app, "_render_remotion_webm", lambda c, *a, **k: seen.append(c))
    monkeypatch.setattr(app, "_write_asset_meta", lambda *a, **k: None)
    for r in RUI:
        try:
            app._make_remotion_look(r, "x", {"canvas": "9x16"}, 2.0, None)
        except Exception:
            pass
    assert sorted(seen) == ["ClaudeChat", "SearchResults"]


# ---- content -----------------------------------------------------------------

def test_the_search_rows_reach_the_component():
    got = app._remotion_look_props(RECIPES["SearchResults"], "", None, {
        "query": "ship it", "results": [{"title": "a", "detail": "d", "score": 0.9}]})
    assert got["query"] == "ship it"
    assert got["results"] == [{"title": "a", "detail": "d", "score": 0.9}]


def test_a_relevance_score_survives_as_a_fraction():
    """It did not. `number` cast to int, so every 0-1 score became 0 or 1
    and the ranking the component exists to show was thrown away."""
    got = app._remotion_look_props(RECIPES["SearchResults"], "", None,
                                   {"results": [{"title": "a", "score": 0.94},
                                                {"title": "b", "score": 0.615}]})
    assert [r["score"] for r in got["results"]] == [0.94, 0.615]


def test_whole_numbers_stay_whole():
    """The int cast was right for counters and bar values; only a field
    that declares itself fractional may keep decimals."""
    assert app._remotion_look_props(
        RECIPES["NumberCounter"], "", None, {"to": 400000.7})["to"] == 400000
    bars = app._remotion_look_props(
        RECIPES["VerticalBarChart"], "", None,
        {"bars": [{"label": "x", "value": 12.7}]})["bars"]
    assert bars[0]["value"] == 12 and isinstance(bars[0]["value"], int)


def test_a_score_outside_the_range_is_clamped():
    got = app._remotion_look_props(RECIPES["SearchResults"], "", None,
                                   {"results": [{"title": "a", "score": 9.9},
                                                {"title": "b", "score": -4}]})
    assert [r["score"] for r in got["results"]] == [1, 0]


def test_a_row_with_no_title_is_dropped():
    got = app._remotion_look_props(RECIPES["SearchResults"], "", None,
                                   {"results": [{"detail": "orphan", "score": 0.5},
                                                {"title": "kept"}]})
    assert [r["title"] for r in got["results"]] == ["kept"]


def test_the_prompt_reaches_the_composer():
    got = app._remotion_look_props(RECIPES["ClaudeChat"], "", None,
                                   {"prompt": "Write the changelog", "modelName": "Opus"})
    assert got["prompt"] == "Write the changelog" and got["modelName"] == "Opus"


@pytest.mark.parametrize("rid", ["SearchResults", "ClaudeChat"])
def test_a_preview_exists_so_the_poster_is_not_empty(rid):
    assert (RECIPES[rid].get("preview") or {}), f"{rid} would warm empty"
