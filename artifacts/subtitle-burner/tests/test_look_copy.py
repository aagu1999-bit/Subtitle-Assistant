"""A graphic's settings, in words a person can act on.

The panel headed a graphic with its component id ("SearchResults") and
named its settings after React props ("Count Label", "Top Label"), listed
alphabetically, with none of it styled -- so labels and boxes ran together
on one line. And a list row with no score drew the literal text "NaN".
"""
import re
import sys
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BURNER))

import look_copy  # noqa: E402

STUDIO = BURNER / "static" / "studio.js"
CSS = BURNER / "static" / "timeline.css"
OVERLAYS = BURNER.parent / "remotion-overlays" / "src"


@pytest.fixture
def client(app_mod):
    return app_mod.app.test_client()


# ---- every setting can be read ----------------------------------------------

def test_no_look_ships_a_setting_without_words(app_mod):
    """A new field with no label and no explanation fails here, not on screen."""
    missing = look_copy.uncovered(
        list(app_mod.REMOTION_RECIPES) + list(app_mod._hyperframes_recipes()))
    assert not missing, "settings nobody could read:\n  " + "\n  ".join(missing)


def test_every_look_has_a_name_and_says_what_it_draws(app_mod):
    for rec in list(app_mod.REMOTION_RECIPES) + list(app_mod._hyperframes_recipes()):
        title, about = look_copy.look_title(rec), look_copy.look_about(rec)
        assert title and about.endswith("."), rec["id"]
        if re.search(r"[a-z][A-Z]", rec["id"]):
            assert title != rec["id"], (
                f"{rec['id']} is headed with its component name")


def test_copy_never_names_a_field_the_look_does_not_have(app_mod):
    """Copy for a field that was renamed away is copy for nothing."""
    by_id = {r["id"]: r for r in
             list(app_mod.REMOTION_RECIPES) + list(app_mod._hyperframes_recipes())
             + list(app_mod._effects_wired())}
    for look_id, copy in look_copy.LOOKS.items():
        assert look_id in by_id, f"copy for a look that does not exist: {look_id}"
        fields = by_id[look_id].get("fields") or {}
        for name, c in (copy.get("fields") or {}).items():
            assert name in fields, f"{look_id}.{name} is not a field of that look"
            for col in (c.get("cols") or {}):
                assert col in fields[name].get("cols", {}), f"{look_id}.{name}.{col}"


def test_copy_adds_words_and_changes_nothing_the_gate_reads(app_mod):
    rec = next(r for r in app_mod.REMOTION_RECIPES if r["id"] == "SearchResults")
    before = repr(rec["fields"])
    said = look_copy.describe(rec)
    assert repr(rec["fields"]) == before, "describing a look edited its recipe"
    score = next(c for f in said["fields"] if f["name"] == "results"
                 for c in f["cols"] if c["name"] == "score")
    assert score["type"] == "number" and score["max"] == 1 and score["required"] is False


# ---- the endpoint -----------------------------------------------------------

def test_the_settings_arrive_in_the_order_they_were_written(client):
    """A JSON object sorts its keys, which put "Count label" above "Query"."""
    d = client.get("/looks/fields?engine=remotion&id=SearchResults").get_json()
    assert [f["name"] for f in d["list"]] == [
        "query", "placeholder", "countLabel", "topLabel", "results"]
    assert d["title"] == "Search list" and "not a real search" in d["about"]
    assert set(d["fields"]) == {f["name"] for f in d["list"]}, "raw spec and list disagree"


def test_the_search_list_says_what_each_setting_is(client):
    d = client.get("/looks/fields?engine=remotion&id=SearchResults").get_json()
    by = {f["name"]: f for f in d["list"]}
    assert by["query"]["label"] == "Search words"
    assert by["countLabel"]["label"] == "Line above the list"
    assert by["countLabel"]["blank"] == "{n} results" and by["countLabel"]["more"] is True
    assert "blank" not in by["topLabel"] and "Without scores" in by["topLabel"]["hint"]
    assert "more" not in by["query"] and "more" not in by["results"]
    cols = {c["name"]: c for c in by["results"]["cols"]}
    assert cols["title"]["required"] is True and cols["title"]["label"] == "Name"
    assert "no number" in cols["score"]["hint"]


def test_the_google_card_explains_itself_in_sentences(client):
    d = client.get("/looks/fields?engine=remotion&id=SerpCard").get_json()
    by = {f["name"]: f for f in d["list"]}
    assert d["title"] == "Google result card"
    assert by["pick"]["hint"].startswith("1 is the top result")
    assert "refused" in by["title"]["hint"] and by["title"]["more"] is True


def test_a_background_says_there_is_nothing_to_set(client):
    d = client.get("/looks/fields?engine=remotion&id=Aurora").get_json()
    assert d["editable"] is False and d["list"] == []
    assert "nothing to type" in d["about"]


# ---- the panel --------------------------------------------------------------

def test_every_class_the_panel_uses_is_styled():
    """The whole bug: markup in one file, no rules in the other."""
    js = STUDIO.read_text(encoding="utf-8")
    block = js[js.index("function lookFieldList("):js.index("function previewUrl(")]
    css = CSS.read_text(encoding="utf-8")
    used = set(re.findall(r'class="((?:lk|tl-prop)[^"$]*)', block))
    names = {n for group in used for n in group.split() if n.startswith(("lk-", "tl-prop"))}
    assert names, "found no classes to check"
    unstyled = sorted(n for n in names if not re.search(rf"\.{re.escape(n)}(?![\w-])", css))
    assert not unstyled, f"drawn with no CSS rule: {unstyled}"


def test_the_classes_the_older_panels_use_are_styled_too():
    css = CSS.read_text(encoding="utf-8")
    for rule in (r"\.tl-prop \{", r"\.tl-prop-hint \{", r"\.tl-prop-check \{",
                 r"\.tl-prop textarea"):
        assert re.search(rule, css), f"no rule for {rule}"


def test_the_panel_is_built_from_the_described_list_not_the_key_names():
    js = STUDIO.read_text(encoding="utf-8")
    body = js[js.index("async function renderRemotionLookProps("):js.index("function previewUrl(")]
    assert "lookFieldList(meta)" in body and "Object.keys(meta.fields)" not in body
    assert "meta.title" in js and "meta.about" in js
    assert "🧩 ${esc(id)}" not in body, "the panel is still headed with the component id"


def test_a_table_is_edited_in_boxes_not_typed_with_pipes():
    js = STUDIO.read_text(encoding="utf-8")
    block = js[js.index("function lkItem("):js.index("function provenanceLine(")]
    assert 'split("|")' not in block and 'join(" | ")' not in block
    assert "data-col" in block and 'data-act="lk-add"' in block and 'data-act="lk-del"' in block


def test_an_empty_box_in_a_row_is_absent_not_zero():
    """An empty score sent as 0 would draw "0" where nothing was typed."""
    js = STUDIO.read_text(encoding="utf-8")
    block = js[js.index("function readFields("):js.index("function lkRefreshList(")]
    assert 'if (raw === "") return;' in block


# ---- the search list --------------------------------------------------------

def test_a_row_with_no_score_draws_no_number():
    """Math.round(undefined * 100) is NaN, and it was drawn as text."""
    src = (OVERLAYS / "vendor/remotionui/scenes/search-results-populate.tsx").read_text(
        encoding="utf-8")
    assert "Math.round(result.score * 100)" not in src
    assert "score?: number" in src and "scoreOf(result) === null ? null" in src
    assert "b.score - a.score" in src and "scoreOf(result) ?? -1" in src


def test_no_ranking_means_no_best_match_tag():
    src = (OVERLAYS / "looks/SearchResults.tsx").read_text(encoding="utf-8")
    assert "topLabel={tag}" in src and 'results && !ranked ? ""' in src


def test_the_gate_keeps_a_row_that_has_only_a_name(app_mod):
    rec = next(r for r in app_mod.REMOTION_RECIPES if r["id"] == "SearchResults")
    kept = app_mod._look_content(rec, {"query": "social clubs in New Jersey",
                                       "results": [{"title": "Onyx Tennis Club"},
                                                   {"title": "EO Run Club", "score": 0.8}]})
    assert kept["results"][0] == {"title": "Onyx Tennis Club"}
    assert kept["results"][1]["score"] == 0.8


def test_a_graphics_own_settings_come_before_the_layout_sliders():
    """They were the last thing in the layout section: opening a lower third
    showed start, opacity, trims, presets, four position sliders, fit, fades,
    entrance, border and sound -- and the name to type only after scrolling
    past all of it. Seen only in the running app, never in a test page."""
    js = (BURNER / "static" / "timeline.js").read_text(encoding="utf-8")
    branch = js[js.index('} else if (t === "overlay") {'):]
    branch = branch[:branch.index('propSection(c.device ? ')]
    host = branch.index('id="tlDeviceProps"')
    assert host < branch.index('let ovBody = "";'), "the fields are back under the sliders"
    assert branch.count('id="tlDeviceProps"') == 1
    css = (BURNER / "static" / "timeline.css").read_text(encoding="utf-8")
    assert ".tl-device-first" in css
