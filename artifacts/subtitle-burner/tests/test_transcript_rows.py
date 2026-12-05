"""The transcript's phrase rows, and the speaker control on each.

Three things a person hit in the running app and no test noticed, because
each is only wrong when the pieces are put together:

* A row has four parts and the grid had three columns, so the words were
  poured into the 28px column meant for the cut button -- one word a line,
  clipped at the edge.
* The "who said this" menu was stacked UNDER the panel the transcript sits
  in on a desktop, so clicking the speaker did nothing you could see.
* Speakers defaulted to "Up to 6", which reads as "look for six people".
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent


def _rule(css: str, selector: str) -> str:
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
    assert m, f"no {selector} rule"
    return m.group(1)


def _columns(template: str) -> int:
    """How many tracks a grid-template-columns value names."""
    depth, n, in_token = 0, 0, False
    for ch in template.strip():
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch.isspace() and depth == 0:
            in_token = False
        elif not in_token:
            in_token = True
            n += 1
    return n


def test_a_phrase_row_has_a_column_for_every_part_it_draws():
    js = (BURNER / "static" / "timeline.js").read_text(encoding="utf-8")
    fn = js[js.index("function renderTranscriptWords("):]
    fn = fn[:fn.index("function cutPhraseWords(")]
    parts = re.findall(r"\brow\.appendChild\((\w+)\)", fn)
    assert parts == ["timeEl", "spkEl", "textEl", "delBtn"], parts

    css = (BURNER / "static" / "timeline.css").read_text(encoding="utf-8")
    template = re.search(r"grid-template-columns:\s*([^;]+);",
                         _rule(css, ".tl-phrase-row")).group(1)
    assert _columns(template) == len(parts), (
        f"{len(parts)} parts in a {_columns(template)}-column grid "
        f"({template.strip()}): the extra one wraps and the words land in "
        "whichever column is left")
    # The words get the column that stretches, not a fixed sliver.
    assert "1fr" in template, template


def test_the_speaker_menu_opens_above_the_panel_the_transcript_sits_in():
    tl = (BURNER / "static" / "timeline.css").read_text(encoding="utf-8")
    base = (BURNER / "static" / "style.css").read_text(encoding="utf-8")
    z = lambda body: int(re.search(r"z-index:\s*(\d+)", body).group(1))
    menu = z(_rule(tl, ".tl-spk-menu"))
    modal = z(_rule(base, ".ai-edit-modal"))
    assert menu > modal, (
        f"the speaker menu (z {menu}) opens under the workspace modal "
        f"(z {modal}); the chip takes the click and nothing appears")


def test_the_speaker_count_is_worked_out_unless_you_say_otherwise():
    html = (BURNER / "templates" / "index.html").read_text(encoding="utf-8")
    sel = html[html.index('id="analyzeMaxSpeakers"'):]
    sel = sel[:sel.index("</select>")]
    chosen = re.findall(r'<option value="([^"]*)"\s+selected', sel)
    assert chosen == [""], f"the default must set no count; got {chosen!r}"
    # The ceilings and the exact counts are still there to pick.
    assert 'value="6"' in sel and 'value="exact:2"' in sel

    node = shutil.which("node")
    if not node:
        pytest.skip("node not on PATH")
    js = (BURNER / "static" / "app.js").read_text(encoding="utf-8")
    block = js[js.index("function analyzeSpeakerOptions()"):
               js.index("window.analyzeSpeakerOptions")]
    harness = """
var vals = {analyzeMaxSpeakers: "", analyzeSensitivity: "auto"};
global.document = {getElementById: (id) => ({value: vals[id]})};
console.log(JSON.stringify(analyzeSpeakerOptions()));
"""
    out = subprocess.run([node, "-e", block + harness],
                         capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == {"sensitivity": "auto"}, out


def test_words_are_not_painted_in_the_speakers_colour():
    """The chip and the rail say who; the words have to stay readable."""
    js = (BURNER / "static" / "timeline.js").read_text(encoding="utf-8")
    fn = js[js.index("function renderTranscriptWords("):]
    fn = fn[:fn.index("function cutPhraseWords(")]
    assert "sp.style.color" not in fn
    assert "other-speaker" in fn
    css = (BURNER / "static" / "timeline.css").read_text(encoding="utf-8")
    assert ".tl-tword.other-speaker" in css
