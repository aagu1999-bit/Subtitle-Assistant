"""The search result card: one organic result, lifted off a search page.

A graphic that looks exactly like a search result is a claim that a search
engine returned exactly that. So this module has one rule, and everything in
it exists to make the rule structural rather than a promise:

    every field on the card traces to a search response, or it is not drawn.

What that means in practice:

  - The only things a person or a model may SUPPLY are a query and which
    result to use. Neither is drawn.
  - source, favicon, displayed link and date are never typed. They come from
    the response, and one the response did not carry is absent -- no
    placeholder, no default, no plausible guess. A default date on a search
    result is not a cosmetic fallback, it is a forged search result.
  - title, snippet and the bolded run CAN be corrected, because the response
    is sometimes cut in the wrong place. A correction is accepted only when
    it is a contiguous run of the text the response actually returned, and
    what is drawn is the response's own characters for that run, with an
    ellipsis wherever something was cut. A correction that is not found is
    rejected and reported; it is never drawn.
  - No response -- no key, the request failed, zero organic results -- means
    no card. The caller must not fall back to drawing something else.

Nothing here imports Flask or touches Remotion, so all of it is testable
with a dict and a fake HTTP function.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

SERPAPI_URL = "https://serpapi.com/search.json"
ENGINE = "google"

QUERY_MAX = 120
TITLE_MAX = 160
SNIPPET_MAX = 400
MAX_RESULTS = 10
MAX_HIGHLIGHTS = 4


class SerpCardError(RuntimeError):
    """The card cannot be drawn. The message is written for the person."""


_WS = re.compile(r"\s+")
_EDGE_ELLIPSIS = re.compile(r"^(?:\s|…|\.{2,})+|(?:\s|…|\.{2,})+$")


def _clean(value, cap: int) -> str:
    if value is None or isinstance(value, (dict, list)):
        return ""
    return _WS.sub(" ", str(value)).strip()[:cap]


def norm_query(query) -> str:
    return _clean(query, QUERY_MAX)


def cache_path(cache_dir: Path, query: str) -> Path:
    key = hashlib.sha1(f"{ENGINE}|{norm_query(query).casefold()}".encode()).hexdigest()[:16]
    return Path(cache_dir) / f"serp_{key}.json"


def derive_displayed_link(url: str) -> str:
    """`https://host › seg › seg`, the way a result line shows a URL.

    Used only when the response carried no displayed link of its own. It is
    still derived from the response's URL and nothing else.
    """
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return ""
    segs = [unquote(s) for s in parts.path.split("/") if s]
    return " › ".join([f"{parts.scheme}://{parts.netloc}", *segs])


def normalize_result(raw: dict, position: int) -> dict | None:
    """One organic result, reduced to what the card can draw.

    Returns None for a row with no title or no usable link: without those
    there is no result to show, only a fragment of one.
    """
    if not isinstance(raw, dict):
        return None
    title = _clean(raw.get("title"), TITLE_MAX)
    link = _clean(raw.get("link"), 2000)
    if not title or urlsplit(link).scheme not in ("http", "https"):
        return None
    out = {"position": position, "title": title, "link": link}
    snippet = _clean(raw.get("snippet"), SNIPPET_MAX)
    for key, val in (
        ("source", _clean(raw.get("source"), 80)),
        ("displayed_link", _clean(raw.get("displayed_link"), 200)
         or derive_displayed_link(link)),
        ("date", _clean(raw.get("date"), 40)),
        ("snippet", snippet),
    ):
        if val:
            out[key] = val
    favicon = _clean(raw.get("favicon"), 2000)
    if urlsplit(favicon).scheme == "https":
        out["favicon_url"] = favicon
    words = raw.get("snippet_highlighted_words")
    if snippet and isinstance(words, list):
        runs = [r for r in (_find_run(snippet, w) for w in words[:MAX_HIGHLIGHTS * 2])
                if r is not None]
        if runs:
            out["highlighted"] = [snippet[a:b] for a, b in runs][:MAX_HIGHLIGHTS]
    return out


def fetch(query: str, *, key: str, cache_dir: Path, http_get,
          refresh: bool = False, now=time.time) -> dict:
    """The stored search response for a query, fetching it once.

    `http_get(url, params, timeout)` must return an object with
    `.status_code` and `.json()` -- `requests.get` does.

    The response is kept on disk and never expires on its own: a placed card
    says "this is what the search returned", and re-rendering it next month
    must not quietly swap in a different result. `refresh` is how a person
    asks for today's.
    """
    q = norm_query(query)
    if not q:
        raise SerpCardError("A search result card needs something to search for.")
    path = cache_path(cache_dir, q)
    if not refresh and path.exists():
        try:
            rec = json.loads(path.read_text(encoding="utf-8"))
            if rec.get("results"):
                return rec
        except (OSError, ValueError):
            pass
    if not key:
        raise SerpCardError(
            "A search result card needs a real search. Add SERPAPI_API_KEY "
            "to this app's secrets; without it there is no result to show.")
    try:
        resp = http_get(SERPAPI_URL,
                        params={"engine": ENGINE, "q": q, "api_key": key,
                                "num": MAX_RESULTS},
                        timeout=25)
        status = int(getattr(resp, "status_code", 0) or 0)
        body = resp.json() if status < 400 else {}
    except SerpCardError:
        raise
    except Exception as e:  # network, DNS, a non-JSON body
        raise SerpCardError(f"The search did not come back ({type(e).__name__}).") from e
    if status >= 400:
        raise SerpCardError(f"The search was refused (HTTP {status}).")
    organic = body.get("organic_results") if isinstance(body, dict) else None
    results = []
    for i, raw in enumerate(organic if isinstance(organic, list) else []):
        row = normalize_result(raw, int(raw.get("position") or i + 1)
                               if isinstance(raw, dict) else i + 1)
        if row:
            results.append(row)
        if len(results) >= MAX_RESULTS:
            break
    if not results:
        raise SerpCardError(f"The search for “{q}” returned no results to show.")
    rec = {"query": q, "engine": ENGINE,
           "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now())),
           "results": results}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass  # still a real response; it just will not be reused
    return rec


def _find_run(real: str, typed) -> tuple[int, int] | None:
    """Where `typed` occurs in `real`, as a contiguous run.

    Case and spacing are forgiven, because the person is copying text they
    can see; words are not. Leading and trailing ellipses are ignored, since
    the panel shows cut text with them and they would be typed straight back.
    """
    t = _EDGE_ELLIPSIS.sub("", _clean(typed, SNIPPET_MAX))
    if not t or not real:
        return None
    pattern = r"\s+".join(re.escape(w) for w in t.split())
    m = re.search(pattern, real, re.IGNORECASE)
    return (m.start(), m.end()) if m else None


def _cut(real: str, run: tuple[int, int]) -> str:
    """`real` cut down to `run`, with an ellipsis wherever text was removed."""
    a, b = run
    tail = real[b:].strip()
    if tail in (".", "!", "?"):          # a lone full stop is not a cut
        b, tail = len(real.rstrip()), ""
    text = real[a:b].strip()
    if real[:a].strip():
        text = "… " + text
    if tail:
        text = text.rstrip(" .…") + " …"
    return text


def _parts(snippet: str, runs: list[tuple[int, int]]) -> list[dict]:
    """The snippet as [{t, b}] pieces, so nothing downstream matches text."""
    out: list[dict] = []
    at = 0
    for a, b in sorted(runs):
        if a < at:                         # overlaps an earlier run
            continue
        if a > at:
            out.append({"t": snippet[at:a], "b": False})
        out.append({"t": snippet[a:b], "b": True})
        at = b
    if at < len(snippet):
        out.append({"t": snippet[at:], "b": False})
    return out


def resolve(record: dict, pick=1, overrides: dict | None = None) -> dict:
    """The card for one result of a stored response.

    Returns {"card", "content", "rejected", "provenance"}:
      card       what the component draws; absent keys draw nothing
      content    what the properties panel shows back, i.e. what was kept
      rejected   corrections that were not found in the response
      provenance the query, position, link and fetch time behind the card
    """
    results = (record or {}).get("results") or []
    try:
        n = int(float(pick))
    except (TypeError, ValueError):
        n = 1
    if not results:
        raise SerpCardError("There is no search response behind this card.")
    if n < 1 or n > len(results):
        raise SerpCardError(
            f"That search returned {len(results)} result"
            f"{'' if len(results) == 1 else 's'}; there is no number {n}.")
    res = results[n - 1]
    ov = overrides if isinstance(overrides, dict) else {}
    rejected: list[dict] = []

    title = res["title"]
    if _clean(ov.get("title"), TITLE_MAX):
        run = _find_run(res["title"], ov["title"])
        if run is None:
            rejected.append({"field": "title", "typed": _clean(ov["title"], 80),
                             "why": "not part of the title the search returned"})
        else:
            title = _cut(res["title"], run)

    snippet = res.get("snippet", "")
    if snippet and _clean(ov.get("snippet"), SNIPPET_MAX):
        run = _find_run(snippet, ov["snippet"])
        if run is None:
            rejected.append({"field": "snippet", "typed": _clean(ov["snippet"], 80),
                             "why": "not part of the snippet the search returned"})
        else:
            snippet = _cut(snippet, run)

    typed_hl = ov.get("highlighted")
    typed_hl = [typed_hl] if isinstance(typed_hl, str) else typed_hl
    wanted = [h for h in (typed_hl if isinstance(typed_hl, list) else [])
              if _clean(h, 120)][:MAX_HIGHLIGHTS]
    runs: list[tuple[int, int]] = []
    if snippet:
        source_runs = wanted if wanted else res.get("highlighted", [])
        for h in source_runs:
            run = _find_run(snippet, h)
            if run is None:
                if wanted:
                    rejected.append({"field": "highlighted", "typed": _clean(h, 80),
                                     "why": "not found in the snippet"})
                continue
            runs.append(run)
        if wanted and not runs:
            # Every correction missed: bold what the search bolded rather
            # than silently bolding nothing.
            runs = [r for r in (_find_run(snippet, h) for h in res.get("highlighted", []))
                    if r is not None]
    parts = _parts(snippet, runs) if snippet else []

    card: dict = {"title": title}
    for key, src in (("source", "source"), ("displayedLink", "displayed_link"),
                     ("date", "date")):
        if res.get(src):
            card[key] = res[src]
    if parts:
        card["snippetParts"] = parts
    content: dict = {"query": record.get("query", ""), "pick": n, "title": title}
    if snippet:
        content["snippet"] = snippet
    bold = [p["t"] for p in parts if p["b"]]
    if bold:
        content["highlighted"] = bold
    return {
        "card": card,
        "content": content,
        "rejected": rejected,
        "favicon_url": res.get("favicon_url", ""),
        "provenance": {"engine": record.get("engine", ENGINE),
                       "query": record.get("query", ""),
                       "position": res.get("position", n),
                       "link": res["link"],
                       "fetched_at": record.get("fetched_at", "")},
    }
