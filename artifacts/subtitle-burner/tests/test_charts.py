"""Charts draw the user's numbers, or they draw nothing of their own.

Three looks put figures on screen and none of them could be told what the
figures were. The values lived in module scope, so every render of every
project showed the same ones:

    vertical-bar-chart.element.tsx   const data = Jonny 34, Igor 89, Mehmet 163
    line-chart.element.tsx           const data = Mar..Sep, 24..74
    number-counter.element.tsx       Math.round(progress * 24813)

A chart is the worst place for that. "WATCH THIS" as a placeholder headline
is obviously a placeholder; a bar chart captioned Jonny/Igor/Mehmet in a
published video reads as data the user is asserting.

Two traps came with the numbers, and both are guarded below:

  * the line chart's badge was `{value}K`, so a series of 3300 rendered
    "3300K" -- a unit nobody supplied, three orders of magnitude out; and
  * its y axis was fixed at 20..80, so anything outside silently drew off
    the top of the chart, or flat along it, and still looked like a chart.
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


# ---- the pipe ---------------------------------------------------------------

@pytest.mark.parametrize("rid", ["NumberCounter", "VerticalBarChart", "LineChart"])
def test_a_chart_given_nothing_still_renders_its_own_defaults(app_mod, recs, rid):
    """The default render must not change. These are live looks."""
    got = content_of(app_mod, app_mod._remotion_look_props(recs[rid], "a chart", None, None))
    for key in ("bars", "series", "to", "prefix", "suffix", "unit"):
        assert key not in got, f"{rid} invented a {key} when given no content"


def test_bars_reach_the_bar_chart(app_mod, recs):
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs["VerticalBarChart"], "", None,
        {"bars": [{"label": "Lagos", "value": 120},
                  {"label": "Nairobi", "value": 198, "highlighted": True}]}))
    assert got["bars"] == [{"label": "Lagos", "value": 120},
                           {"label": "Nairobi", "value": 198, "highlighted": True}]


def test_a_series_and_its_unit_reach_the_line_chart(app_mod, recs):
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs["LineChart"], "", None,
        {"series": [{"label": "Q1", "value": 1200}, {"label": "Q2", "value": 4100}],
         "unit": "$"}))
    assert got["series"] == [{"label": "Q1", "value": 1200}, {"label": "Q2", "value": 4100}]
    assert got["unit"] == "$"


def test_a_figure_reaches_the_counter(app_mod, recs):
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs["NumberCounter"], "", None, {"to": 400000, "prefix": "$", "suffix": "+"}))
    assert got["to"] == 400000 and got["prefix"] == "$" and got["suffix"] == "+"


def test_a_unit_is_a_unit_and_not_a_phrase(app_mod, recs):
    """Text fields have their whitespace normalised away, so a suffix is
    glued to the number: " raised" would render "400,000raised". The cap is
    what stops the model trying."""
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs["NumberCounter"], "", None, {"suffix": " raised"}))
    assert got["suffix"] == "rai", "a phrase got through as a unit"


# ---- the gate ---------------------------------------------------------------

def test_a_row_missing_what_the_chart_needs_is_dropped(app_mod, recs):
    """A bar with no label draws as a blank column; worse than no bar."""
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs["VerticalBarChart"], "", None,
        {"bars": [{"label": "ok", "value": 5}, {"label": "no value"},
                  {"value": 9}, "not a dict", 42, None]}))
    assert got["bars"] == [{"label": "ok", "value": 5}]


def test_rows_are_capped_and_their_columns_clamped(app_mod, recs):
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs["VerticalBarChart"], "", None,
        {"bars": [{"label": "x" * 200, "value": 10 ** 12, "nope": "drop"}]
                 + [{"label": f"b{i}", "value": i} for i in range(20)]}))
    bars = got["bars"]
    assert len(bars) <= 6, "max_rows was not enforced"
    assert len(bars[0]["label"]) == 14, "a label was not cut to the recipe's limit"
    assert bars[0]["value"] == 999_999_999, "a value was not clamped"
    assert "nope" not in bars[0], "an undeclared column was forwarded"


def test_a_series_too_short_to_be_a_line_is_still_only_data(app_mod, recs):
    """One reading is not a trend. The component falls back; the gate does
    not have to, but it must not crash or invent a second point."""
    got = content_of(app_mod, app_mod._remotion_look_props(
        recs["LineChart"], "", None, {"series": [{"label": "Q1", "value": 5}]}))
    assert got["series"] == [{"label": "Q1", "value": 5}]


def test_rows_that_are_not_a_list_are_ignored(app_mod, recs):
    for junk in ("a string", 7, {"label": "x", "value": 1}, True):
        got = content_of(app_mod, app_mod._remotion_look_props(
            recs["VerticalBarChart"], "", None, {"bars": junk}))
        assert "bars" not in got, f"{junk!r} was accepted as rows"


# ---- the components ---------------------------------------------------------

def test_no_chart_reads_its_numbers_from_module_scope():
    """`const data = [...]` consumed directly by the component is the bug."""
    for name in ("vertical-bar-chart.element.tsx", "line-chart.element.tsx"):
        src = code(LOOKS / name)
        assert not re.search(r"^const data = \[", src, re.M), (
            f"{name} still reads a module-level `data`")


def test_the_counter_has_no_figure_welded_into_it():
    src = code(LOOKS / "number-counter.element.tsx")
    hits = [n for n, line in enumerate(src.splitlines(), 1)
            if "24813" in line and "DEFAULT_TO" not in line]
    assert not hits, f"24813 is still used directly at line(s) {hits}"
    assert "progress * target" in src, "the counter is not counting to a prop"


def test_the_line_chart_does_not_assume_thousands():
    """`{latestPoint.value}K` turned a series of 3300 into 3300K."""
    src = code(LOOKS / "line-chart.element.tsx")
    assert "{latestPoint.value}K" not in src, "the K suffix is still unconditional"
    assert "unitSuffix" in src


def test_the_line_chart_axis_follows_the_data():
    src = code(LOOKS / "line-chart.element.tsx")
    assert "axisFor" in src, "the axis is still fixed"
    assert not re.search(r"^const MIN_VALUE = 20;", src, re.M)


@pytest.mark.parametrize("wrapper,prop", [
    ("VerticalBarChart.tsx", "bars"),
    ("LineChart.tsx", "series"),
    ("NumberCounter.tsx", "to"),
])
def test_the_wrapper_forwards_the_content_to_the_element(wrapper, prop):
    """A prop the recipe validates and the wrapper drops is the oldest bug
    in this repo: the capability exists and nothing reads it."""
    src = code(LOOKS / wrapper)
    assert f"{prop}={{{prop}}}" in src, f"{wrapper} never passes {prop} on"


@pytest.mark.parametrize("wrapper", ["VerticalBarChart.tsx", "LineChart.tsx"])
def test_a_chart_is_given_a_box_to_draw_in(wrapper):
    """LookFrame centres its child in an auto-sized div. An element whose
    root is width/height:100% then resolves to nothing: the bar chart
    collapsed to a 168px sliver of labels with no bars, and the line chart
    to a 295px column. Both were rendering that way in real videos."""
    src = code(LOOKS / wrapper)
    m = re.search(r"style=\{\{([^}]*)\}\}", src)
    assert m, f"{wrapper} passes no style to its element"
    assert "width:" in m.group(1) and "height:" in m.group(1), (
        f"{wrapper} gives its element no explicit box: {m.group(1)!r}")
