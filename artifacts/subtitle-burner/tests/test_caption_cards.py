"""A caption card never holds two people's words.

The report: the transcript looked hard-coded to three words a row, and when
one person finished on the second word of a row the next person's first
word was swallowed into it.

It was. Captions were cut every N words (the caption style's group size,
3 by default) with no regard for who was speaking, in four places: the
burned captions, the SRT/VTT export, the Timeline transcript rows and the
live caption preview. A row shows ONE speaker chip, so the other person's
word sat under the wrong name -- and reassigning the row moved it too.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent
A, B = "SPEAKER_00", "SPEAKER_01"


def _words(spec):
    """spec: "a1:A a2:A b1:B x" -> words half a second apart."""
    out = []
    for i, tok in enumerate(spec.split()):
        word, _, who = tok.partition(":")
        w = {"word": word, "start": i * 0.5, "end": i * 0.5 + 0.4}
        if who:
            w["speaker"] = {"A": A, "B": B}[who]
        out.append(w)
    return out


def _texts(groups):
    return [" ".join(w["word"] for w in g) for g in groups]


# ---- the rule ---------------------------------------------------------------

def test_the_next_persons_first_word_is_not_swallowed(app_mod):
    """Five words from one person, then four from the other, three a card.
    It used to be [a1 a2 a3] [a4 a5 b1] [b2 b3 b4]."""
    words = _words("a1:A a2:A a3:A a4:A a5:A b1:B b2:B b3:B b4:B")
    assert _texts(app_mod.group_words(words, 3)) == \
        ["a1 a2 a3", "a4 a5", "b1 b2 b3", "b4"]
    for g in app_mod.group_words(words, 3):
        assert len({w["speaker"] for w in g}) == 1


@pytest.mark.parametrize("size", [1, 2, 3, 4, 5])
def test_a_transcript_with_no_speakers_is_cut_exactly_as_before(app_mod, size):
    words = _words("a b c d e f g h i j k")
    plain = [words[i:i + size] for i in range(0, len(words), size)]
    assert app_mod.group_words(words, size) == plain


def test_a_word_nobody_was_given_does_not_break_a_card(app_mod):
    """Only a CHANGE of speaker ends a card early. A word the analyser left
    unlabelled stays with the words around it."""
    words = _words("a1:A um a2:A b1:B uh b2:B")
    assert _texts(app_mod.group_words(words, 3)) == ["a1 um a2", "b1 uh b2"]
    words = _words("a1:A um b1:B b2:B")
    assert _texts(app_mod.group_words(words, 3)) == ["a1 um", "b1 b2"]


def test_a_quick_back_and_forth_gets_a_card_each(app_mod):
    words = _words("really:A yes:B why:A because:B it:B works:B")
    assert _texts(app_mod.group_words(words, 3)) == \
        ["really", "yes", "why", "because it works"]


# ---- the browser cuts the same cards ----------------------------------------

def _js_groups(words, size):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not on PATH")
    js = (BURNER / "static" / "app.js").read_text(encoding="utf-8")
    fn = js[js.index("function captionWordGroups("):
            js.index("window.captionWordGroups")]
    body = (fn + f";const out = captionWordGroups({json.dumps(words)}, {size});"
            "console.log(JSON.stringify(out.map((g) => "
            "[g.from, g.words.map((w) => w.word)])));")
    res = subprocess.run([node, "-e", body], capture_output=True, text=True,
                         check=True)
    return json.loads(res.stdout)


@pytest.mark.parametrize("spec", [
    "a1:A a2:A a3:A a4:A a5:A b1:B b2:B b3:B b4:B",
    "a b c d e f g h i j k",
    "a1:A um a2:A b1:B uh b2:B",
    "a1:A um b1:B b2:B",
    "really:A yes:B why:A because:B it:B works:B",
    "x y a1:A b1:B z",
])
@pytest.mark.parametrize("size", [1, 2, 3, 5])
def test_the_page_and_the_render_cut_the_same_cards(app_mod, spec, size):
    words = _words(spec)
    py = app_mod.group_words(words, size)
    js = _js_groups(words, size)
    assert [g[1] for g in js] == [[w["word"] for w in g] for g in py]
    # `from` is the index of each card's first word.
    assert [g[0] for g in js] == [words.index(g[0]) for g in py]


def test_every_place_that_draws_cards_uses_the_one_rule():
    """Four readers of one grouping. A fifth plain slice is this bug again."""
    tl = (BURNER / "static" / "timeline.js").read_text(encoding="utf-8")
    app_js = (BURNER / "static" / "app.js").read_text(encoding="utf-8")
    rows = tl[tl.index("function renderTranscriptWords("):
              tl.index("function cutPhraseWords(")]
    assert "captionWordGroups(transcriptWords, groupSize)" in rows
    assert not re.search(r"slice\(\s*\w+\s*,\s*\w+\s*\+\s*groupSize\s*\)", tl)
    assert tl.count("captionWordGroups(") == 2          # rows + live preview
    assert not re.search(r"slice\(\s*\w+\s*,\s*\w+\s*\+\s*groupSize\s*\)", app_js)
    assert "captionWordGroups(words, groupSize)" in app_js


# ---- what is burned and exported ---------------------------------------------

def _cards(ass: str):
    """The distinct caption cards in an ASS file, tags removed."""
    seen = []
    for line in ass.splitlines():
        if not line.startswith("Dialogue:"):
            continue
        text = re.sub(r"\{[^}]*\}", "", line.split(",", 9)[9]).replace(r"\N", " ")
        text = " ".join(text.split()).lower()
        if text not in seen:
            seen.append(text)
    return seen


def test_a_burned_caption_holds_one_persons_words(app_mod):
    words = _words("alpha:A bravo:A charlie:A delta:A echo:A "
                   "foxtrot:B golf:B hotel:B india:B")
    ass = app_mod.build_ass(words, {"group_size": 3, "smooth_timings": False,
                                    "punchword_emphasis": False},
                            1080, 1920,
                            speaker_colors={A: "#FFD700", B: "#00E5FF"})
    assert _cards(ass) == ["alpha bravo charlie", "delta echo",
                           "foxtrot golf hotel", "india"]


def test_words_that_arrive_unstamped_are_still_split_by_the_analysis(app_mod):
    """A render handed bare words and the diarization beside them (the
    source-time path) cuts the same cards. The turn ends at a full stop,
    as turns do; without one, four words mid-phrase read as the analyser
    slipping (see speaker_tidy) and stay with the sentence."""
    words = [dict(w) for w in _words("alpha bravo charlie delta echo. "
                                     "foxtrot golf hotel india.")]
    diar = [{"start": 0.0, "end": 2.45, "speaker": A},
            {"start": 2.45, "end": 4.5, "speaker": B}]
    ass = app_mod.build_ass(words, {"group_size": 3, "smooth_timings": False,
                                    "punchword_emphasis": False},
                            1080, 1920,
                            speaker_colors={A: "#FFD700", B: "#00E5FF"},
                            diarization=diar)
    assert _cards(ass) == ["alpha bravo charlie", "delta echo.",
                           "foxtrot golf hotel", "india."]


def test_a_speaker_you_set_by_hand_is_not_replaced_at_render(app_mod):
    """Only words with NO speaker are looked up. `echo` was moved to the
    second person by hand and the diarization still says the first."""
    words = [dict(w) for w in _words("alpha bravo charlie delta echo. "
                                     "foxtrot golf hotel india.")]
    words[4]["speaker"] = B
    diar = [{"start": 0.0, "end": 2.45, "speaker": A},
            {"start": 2.45, "end": 4.5, "speaker": B}]
    ass = app_mod.build_ass(words, {"group_size": 3, "smooth_timings": False,
                                    "punchword_emphasis": False},
                            1080, 1920,
                            speaker_colors={A: "#FFD700", B: "#00E5FF"},
                            diarization=diar)
    assert _cards(ass) == ["alpha bravo charlie", "delta",
                           "echo. foxtrot golf", "hotel india."]


def test_the_exported_captions_match_the_burned_ones(app_mod):
    words = _words("alpha:A bravo:A charlie:A delta:A echo:A "
                   "foxtrot:B golf:B hotel:B india:B")
    srt = app_mod._words_to_caption_text(words, 3, "srt")
    cues = [b.strip().splitlines()[-1].lower()
            for b in srt.strip().split("\n\n") if b.strip()]
    assert cues == ["alpha bravo charlie", "delta echo",
                    "foxtrot golf hotel", "india"]


# ---- one word at a time -------------------------------------------------------

def test_one_word_can_be_given_to_the_other_person():
    """The boundary between two turns is where the analyser is most often a
    word out, and a row-sized fix cannot reach a single word."""
    tl = (BURNER / "static" / "timeline.js").read_text(encoding="utf-8")
    rows = tl[tl.index("function renderTranscriptWords("):
              tl.index("function cutPhraseWords(")]
    m = re.search(r'addEventListener\("contextmenu".*?openSpeakerMenu\(sp, clip, \[w\]',
                  rows, flags=re.S)
    assert m, "a word has no way to change who said it"
