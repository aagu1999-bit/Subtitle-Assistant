"""The search result card draws a search response, and nothing else.

A graphic that looks exactly like a search result is a claim that a search
engine returned exactly that. These tests are the claim's proof: each one
names a way a made-up result could reach the screen and shows it cannot.
"""
import json
import re
import sys
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent
REMOTION = BURNER.parent / "remotion-overlays"
sys.path.insert(0, str(BURNER))

import serp_card  # noqa: E402

# The shape SerpAPI documents for one Google organic result.
ORGANIC = [
    {"position": 1,
     "title": "How to Use Claude Co-work Projects to Build a Daily News Brief",
     "link": "https://www.mindstudio.ai/blog/claude-cowork-projects-daily-news-brief",
     "displayed_link": "https://www.mindstudio.ai › blog › claude-cowork-proje...",
     "favicon": "https://serpapi.com/searches/abc/images/fav1.png",
     "date": "Mar 27, 2026",
     "snippet": "Learn how to set up a Claude Co-work project with scheduled "
                "tasks to get a daily personalized news brief delivered "
                "automatically every ...",
     "snippet_highlighted_words": ["Learn how to set up a Claude Co-work project"],
     "source": "MindStudio"},
    {"position": 2,
     "title": "Projects in Cowork",
     "link": "https://support.example.org/articles/projects",
     "snippet": "Projects keep related tasks together."},
    {"position": 3, "title": "", "link": "https://nothing.example.org/"},
    {"position": 4, "title": "A script, not a page", "link": "javascript:alert(1)"},
]


class FakeResponse:
    def __init__(self, body=None, status=200, headers=None, content=b""):
        self._body, self.status_code = body, status
        self.headers, self.content = headers or {}, content

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


def fake_get(body=None, status=200, calls=None):
    def get(url, params=None, timeout=None, **kw):
        if calls is not None:
            calls.append({"url": url, "params": params})
        return FakeResponse(body, status)
    return get


def record(tmp_path, organic=ORGANIC):
    return serp_card.fetch("claude cowork projects", key="k", cache_dir=tmp_path,
                           http_get=fake_get({"organic_results": organic}))


# ---- no response, no card ---------------------------------------------------

def test_without_a_key_there_is_no_card(tmp_path):
    with pytest.raises(serp_card.SerpCardError, match="SERPAPI_API_KEY"):
        serp_card.fetch("anything", key="", cache_dir=tmp_path, http_get=fake_get({}))


def test_without_a_query_there_is_no_card(tmp_path):
    with pytest.raises(serp_card.SerpCardError):
        serp_card.fetch("   ", key="k", cache_dir=tmp_path, http_get=fake_get({}))


@pytest.mark.parametrize("body,status", [
    ({"organic_results": []}, 200),
    ({"error": "Invalid API key"}, 401),
    ({"search_information": {}}, 200),
    (None, 200),
])
def test_a_search_that_returns_nothing_usable_is_an_error(tmp_path, body, status):
    with pytest.raises(serp_card.SerpCardError):
        serp_card.fetch("q", key="k", cache_dir=tmp_path, http_get=fake_get(body, status))
    assert not list(tmp_path.glob("serp_*.json")), "a failed search was cached as a result"


def test_a_network_failure_is_an_error_not_a_blank_result(tmp_path):
    def boom(*a, **kw):
        raise ConnectionError("down")
    with pytest.raises(serp_card.SerpCardError):
        serp_card.fetch("q", key="k", cache_dir=tmp_path, http_get=boom)


# ---- what a response becomes ------------------------------------------------

def test_rows_that_are_not_results_are_dropped(tmp_path):
    rec = record(tmp_path)
    assert [r["title"] for r in rec["results"]] == [ORGANIC[0]["title"], "Projects in Cowork"]


def test_every_drawn_field_comes_from_the_response(tmp_path):
    found = serp_card.resolve(record(tmp_path), 1)
    card = found["card"]
    assert card["source"] == "MindStudio"
    assert card["displayedLink"] == ORGANIC[0]["displayed_link"]
    assert card["date"] == "Mar 27, 2026"
    assert card["title"] == ORGANIC[0]["title"]
    assert "".join(p["t"] for p in card["snippetParts"]) == ORGANIC[0]["snippet"]
    assert [p["t"] for p in card["snippetParts"] if p["b"]] == [
        "Learn how to set up a Claude Co-work project"]
    assert found["favicon_url"] == ORGANIC[0]["favicon"]
    assert found["provenance"]["link"] == ORGANIC[0]["link"]
    assert found["provenance"]["query"] == "claude cowork projects"


def test_a_field_the_response_lacked_is_absent_not_defaulted(tmp_path):
    """No placeholder date, no stand-in site name, no favicon."""
    found = serp_card.resolve(record(tmp_path), 2)
    card = found["card"]
    assert "date" not in card and "source" not in card
    assert found["favicon_url"] == ""
    # The displayed link is derived from the result's own URL and nothing else.
    assert card["displayedLink"] == "https://support.example.org › articles › projects"
    assert all(not p["b"] for p in card["snippetParts"])


def test_a_result_that_does_not_exist_cannot_be_picked(tmp_path):
    with pytest.raises(serp_card.SerpCardError, match="no number 9"):
        serp_card.resolve(record(tmp_path), 9)


def test_the_response_is_fetched_once_and_then_kept(tmp_path):
    calls = []
    get = fake_get({"organic_results": ORGANIC}, calls=calls)
    a = serp_card.fetch("Claude  Cowork projects", key="k", cache_dir=tmp_path, http_get=get)
    b = serp_card.fetch("claude cowork PROJECTS", key="k", cache_dir=tmp_path, http_get=get)
    assert len(calls) == 1 and a == b
    # ... and survives the key going away, so a placed card still re-renders.
    serp_card.fetch("claude cowork projects", key="", cache_dir=tmp_path, http_get=get)
    serp_card.fetch("claude cowork projects", key="k", cache_dir=tmp_path, http_get=get,
                    refresh=True)
    assert len(calls) == 2


# ---- corrections are cuts of the real text, never new text ------------------

def test_a_title_can_be_trimmed_to_a_run_of_the_real_title(tmp_path):
    found = serp_card.resolve(record(tmp_path), 1,
                              {"title": "how to use claude co-work  projects"})
    # The response's own characters, with the cut marked.
    assert found["card"]["title"] == "How to Use Claude Co-work Projects …"
    assert not found["rejected"]


def test_a_title_that_was_not_returned_is_refused(tmp_path):
    found = serp_card.resolve(record(tmp_path), 1,
                              {"title": "Claude Co-work Projects Are a Scam"})
    assert found["card"]["title"] == ORGANIC[0]["title"], "typed text was drawn"
    assert found["rejected"][0]["field"] == "title"


def test_a_snippet_can_be_cut_but_not_rewritten(tmp_path):
    rec = record(tmp_path)
    cut = serp_card.resolve(rec, 1, {"snippet": "get a daily personalized news brief"})
    text = "".join(p["t"] for p in cut["card"]["snippetParts"])
    assert text == "… get a daily personalized news brief …"
    made_up = serp_card.resolve(rec, 1, {"snippet": "guaranteed to double your income"})
    assert "".join(p["t"] for p in made_up["card"]["snippetParts"]) == ORGANIC[0]["snippet"]
    assert made_up["rejected"][0]["field"] == "snippet"


def test_words_cannot_be_skipped_to_change_the_meaning(tmp_path):
    """A cut is one contiguous run. Dropping a word from the middle is a
    different sentence, not a shorter one."""
    organic = [{"title": "Study finds the drug is not safe for children",
                "link": "https://news.example.org/a"}]
    found = serp_card.resolve(record(tmp_path, organic), 1,
                              {"title": "the drug is safe for children"})
    assert found["card"]["title"] == organic[0]["title"]
    assert found["rejected"]


def test_only_text_in_the_snippet_can_be_bolded(tmp_path):
    found = serp_card.resolve(record(tmp_path), 1,
                              {"highlighted": ["scheduled tasks", "money back"]})
    assert [p["t"] for p in found["card"]["snippetParts"] if p["b"]] == ["scheduled tasks"]
    assert [r["typed"] for r in found["rejected"]] == ["money back"]


def test_what_the_panel_shows_back_passes_straight_through_again(tmp_path):
    """Apply with nothing changed must redraw the same card."""
    rec = record(tmp_path)
    first = serp_card.resolve(rec, 1, {"title": "Claude Co-work Projects",
                                       "snippet": "scheduled tasks to get a daily"})
    again = serp_card.resolve(rec, first["content"]["pick"], first["content"])
    assert again["card"] == first["card"] and not again["rejected"]


# ---- the app: typed content never becomes a prop ----------------------------

@pytest.fixture
def serp(app_mod, monkeypatch, tmp_path):
    """The app with a stubbed search, a stubbed renderer and no network."""
    seen = {"searches": []}

    def get(url, params=None, timeout=None, **kw):
        if "search.json" in url:
            seen["searches"].append(params)
            return FakeResponse({"organic_results": ORGANIC})
        return FakeResponse(headers={"content-type": "image/png"},
                            content=b"\x89PNG" + b"\0" * 200)

    def fake_render(comp, props, out, slow=False):
        seen["comp"], seen["props"] = comp, props
        out.write_bytes(b"webm" + b"\0" * 400)

    monkeypatch.setattr(app_mod, "_serp_http_get", get)
    monkeypatch.setattr(app_mod, "_serpapi_api_key", lambda: "k")
    monkeypatch.setattr(app_mod, "_render_remotion_webm", fake_render)
    monkeypatch.setattr(app_mod, "_remotion_copy_public", lambda p: f"staged/{Path(p).name}")
    monkeypatch.setattr(app_mod, "_remotion_ready", lambda: True)
    monkeypatch.setattr(app_mod, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(app_mod, "ASSET_DIR", tmp_path)
    return seen


def _rec(app_mod):
    return next(r for r in app_mod.REMOTION_RECIPES if r["id"] == "SerpCard")


def test_typed_text_is_never_handed_to_the_component(app_mod):
    """The ordinary gate would pass `title` straight through as a prop."""
    props = app_mod._remotion_look_props(_rec(app_mod), "", None, {
        "title": "Scientists confirm it", "snippet": "A made up finding.",
        "source": "Nature", "date": "Today", "query": "x"})
    drawn = {k: v for k, v in props.items() if k not in app_mod.tokens.as_props()}
    assert drawn == {}, f"typed content reached the card: {drawn}"


def test_the_placed_card_is_the_search_response(app_mod, serp):
    info = app_mod._make_remotion_look(_rec(app_mod), "search result card", None, None,
                                       {"query": "claude cowork projects",
                                        "title": "Something nobody returned",
                                        "source": "Nature", "date": "Yesterday"})
    props = serp["props"]
    assert serp["comp"] == "SerpCard"
    assert props["title"] == ORGANIC[0]["title"]
    assert props["source"] == "MindStudio" and props["date"] == "Mar 27, 2026"
    assert props["favicon"].startswith("staged/serp_fav_"), "the favicon was not staged by us"
    dev = info["device"]
    assert dev["provenance"]["link"] == ORGANIC[0]["link"]
    assert dev["rejected"][0]["field"] == "title"
    # What the panel shows back is what was drawn, so it can be corrected.
    assert dev["content"]["title"] == ORGANIC[0]["title"]
    assert dev["content"]["query"] == "claude cowork projects"


def test_the_slash_command_searches_for_its_quoted_phrase(app_mod, serp):
    app_mod._make_remotion_look(_rec(app_mod), 'search result card "best pizza hoboken"',
                                None, None, None)
    assert serp["searches"][0]["q"] == "best pizza hoboken"
    assert serp["searches"][0]["engine"] == "google"


def test_a_card_with_no_search_is_never_drawn_freehand(app_mod, serp, monkeypatch):
    """Every other look falls back to motion.py when it cannot render. Here
    that would be a model drawing a search result nobody searched for."""
    monkeypatch.setattr(app_mod, "_serpapi_api_key", lambda: "")
    drew = []
    monkeypatch.setattr(app_mod, "_design_animation",
                        lambda *a, **k: drew.append(a) or {})
    with pytest.raises(RuntimeError, match="SERPAPI_API_KEY"):
        app_mod._make_animation('search result card "is coffee good for you"', None)
    assert not drew, "fell back to a freehand animation of a search result"


def test_a_favicon_that_is_not_an_image_is_absent(app_mod, serp, monkeypatch):
    def get(url, params=None, timeout=None, **kw):
        if "search.json" in url:
            return FakeResponse({"organic_results": ORGANIC})
        return FakeResponse(headers={"content-type": "image/svg+xml"},
                            content=b"<svg onload='x'/>" * 10)
    monkeypatch.setattr(app_mod, "_serp_http_get", get)
    app_mod._make_remotion_look(_rec(app_mod), "", None, None, {"query": "q"})
    assert "favicon" not in serp["props"]


def test_the_search_endpoint_lists_results_to_choose_from(app_mod, serp):
    client = app_mod.app.test_client()
    got = client.get("/looks/serp/search?q=claude+cowork+projects").get_json()
    assert [r["pick"] for r in got["results"]] == [1, 2]
    assert got["results"][0]["source"] == "MindStudio"
    assert client.get("/looks/serp/search?q=").status_code == 400


def test_the_fields_route_through_the_panel_and_report_what_was_refused(app_mod, serp):
    client = app_mod.app.test_client()
    d = client.post("/looks/render", json={
        "look_id": "SerpCard",
        "content": {"query": "claude cowork projects", "pick": 2,
                    "title": "Totally different headline"}}).get_json()
    assert d["device"]["content"]["title"] == "Projects in Cowork"
    assert d["device"]["rejected"][0]["field"] == "title"
    assert d["clip"]["device"]["provenance"]["position"] == 2


def test_the_model_is_only_offered_the_query_and_the_pick(app_mod):
    line = next(ln for ln in app_mod._look_fields_prompt().splitlines()
                if ln.strip().startswith("SerpCard:"))
    assert "query" in line and "pick" in line
    assert "title" not in line and "snippet" not in line


def test_it_does_not_answer_to_the_other_search_look(app_mod):
    """SearchResults is a made-up ranked list for explaining search. This
    one is a real result. The names must not cross."""
    assert app_mod._match_remotion_recipe("a search result card")["id"] == "SerpCard"
    assert app_mod._match_remotion_recipe("search results populate")["id"] == "SearchResults"


# ---- the component ----------------------------------------------------------

SRC = (REMOTION / "src" / "looks" / "SerpCard.tsx").read_text(encoding="utf-8")


def _code(src):
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return "\n".join(ln for ln in src.splitlines() if not ln.strip().startswith("//"))


def test_it_is_registered_under_the_recipe_id():
    root = (REMOTION / "src" / "Root.tsx").read_text(encoding="utf-8")
    assert re.search(r'<Composition\s+id="SerpCard"\s+component=\{SerpCardLook\}', root)


def test_the_component_has_no_default_content():
    """An absent prop draws nothing. A default would be a forged field."""
    code = _code(SRC)
    destructure = code[code.index("SerpCardLook"):code.index("...tokenProps")]
    assert "=" not in destructure.split("({", 1)[1], "a prop has a default value"
    assert "??" not in re.sub(r"snippetParts \?\? \[\]", "", code), "a fallback value is drawn"
    for field in ("favicon ?", "source ?", "displayedLink ?", "date ?"):
        assert field in code, f"{field.split()[0]} is drawn whether or not it was given"
    assert "if (!title)" in code, "a card with no title is still drawn"


def test_the_component_matches_no_text_of_its_own():
    """Which run is bold is decided once, in serp_card.py, against the
    response. A second matcher here could disagree with it."""
    code = _code(SRC)
    assert ".split(" not in code and "indexOf" not in code and "RegExp" not in code


def test_it_fetches_nothing_while_rendering():
    code = _code(SRC)
    assert "google-fonts" not in code and "loadFont" not in code
    assert "fetch(" not in code


def test_the_recipe_preview_is_a_documentation_specimen(app_mod):
    preview = _rec(app_mod)["preview"]
    assert "example.com" in preview["displayedLink"]
    assert set(preview) <= {"source", "displayedLink", "title", "snippetParts"}
    json.dumps(preview)
