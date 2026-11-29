#!/usr/bin/env python
"""Does every look still fit when the user's words are long?

Parameterising a look is only half the job. The moment a real name or
phrase is longer than the demo one it replaced, it collides or runs off
the frame -- and no static check can see that. A collision is a fact
about drawn pixels, so this renders.

The worst case is not a guess. Every text field in REMOTION_RECIPES
carries a `max`, and `_look_content` caps at it, so the widest string a
user can ever get through the gate is exactly `max` characters. This
feeds each field exactly that, in the two shapes that break differently:

  phrase   words with spaces   -- wrapping and fitting can both help
  token    one unbroken word   -- wrapping cannot help at all, only
                                  fitting or breaking mid-word

Cases are GENERATED from the recipes, like the field prompt is, so a
look migrated to `fields` tomorrow is covered tomorrow without anyone
remembering to add it here.

THE RULE, and why it is not simply "stay in the safe area": a bounding
box cannot tell text from chrome. ClaudeChat is a full-frame cutaway,
the charts sit in panels 1056px wide, and XFollowCard scales a card to
the full frame -- all of them touch the edge by design, and all of them
would fail a flat safe-area assertion while being perfectly correct.
Measured, which is how this was found: a flat safe-area rule called 19
of 25 looks broken, and most of them were not.

So every look is also rendered with SHORT text, and that is the
baseline:

    long text may not draw anywhere the short text does not,
    unless it is inside the safe area.

The first half allows a look's own design to reach the frame edge; the
second allows text to grow into the space the design left for it, like
NameLowerThird filling its 534px plate. What fails is a look whose
footprint GROWS past both -- which is exactly what long text pushing a
layout off screen looks like.

Not in the unit suite: ~4s a still, so the whole sweep is minutes. Run
it beside warm_posters.py.

    python fit_check.py              # every look with a text field
    python fit_check.py NameLowerThird LineChart
    python fit_check.py --report     # print measurements, assert nothing

    # the same, from the repository root
    python artifacts/subtitle-burner/fit_check.py

Either directory works: the script's own directory goes on sys.path, so
its `import app` resolves, and nothing it touches is relative to the
shell's working directory.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("REMOTION_BROWSER_EXECUTABLE", "/usr/bin/google-chrome")

import app  # noqa: E402

try:
    from PIL import Image
except ImportError:  # pragma: no cover - pillow ships with the app
    print("fit_check needs Pillow", file=sys.stderr)
    raise SystemExit(2)

FRAME_W, FRAME_H = 1080, 1920

# The outer band a phone's own UI overlaps. Mirrors SAFE_X/SAFE_Y in
# src/looks/fit.ts -- if you change one, change both.
SAFE_X = 72
SAFE_Y = 120

TEXT_TYPES = {"text", "rows", "lines"}

# Long but ordinary English, so a failure is about width and not about
# some character the font lacks.
_PHRASE = ("Chief Operating Officer and Head of Partnerships and "
           "Commercial Strategy for the Southern Region")
_TOKEN = "Kaiserschmarrnzubereitungsanleitungsentwurfsfassung"
# The baseline. Short enough that no look can be overflowing on it, and
# real words, so a look that measures its text sees something ordinary.
_SHORT = "Ada Nkem went to the studio and filmed it again"


def _phrase(n: int) -> str:
    """A phrase of exactly n characters, never ending mid-space."""
    s = (_PHRASE * 4)[:n].rstrip()
    return s or "x" * n


def _token(n: int) -> str:
    """One unbroken token of exactly n characters."""
    return (_TOKEN * 4)[:n]


def _short(n: int) -> str:
    """The baseline: a few ordinary words, well inside every cap.

    Whole words only. Cutting mid-word would make the baseline itself a
    long-token case, which is the thing being measured against.
    """
    limit = max(1, min(n, 24))
    words = _SHORT.split()
    out = ""
    for w in words:
        nxt = f"{out} {w}".strip()
        if len(nxt) > limit:
            break
        out = nxt
    return out or _SHORT[:limit]


def _fill(spec: dict, shape, small: bool = False) -> object:
    """Worst-case value for one field spec, at the gate's own cap.

    `small` builds the BASELINE instead. It has to reach numbers too, and
    did not at first: a number field took the same value in all three
    cases, so NumberCounter's baseline was as wide as its worst case and
    the comparison exonerated it while it was drawing x=15..1068 -- both
    ends outside the safe band. A check that cannot fail is worse than no
    check, so the baseline number is now genuinely small.
    """
    t = spec.get("type")
    if t == "text":
        return shape(int(spec.get("max") or 48))
    if t == "number":
        lo, hi = spec.get("min", 0), spec.get("max", 999)
        if spec.get("float"):
            return max(lo, min(hi, 1))
        n = min(hi, 12 if small else 999999999)
        return max(lo, n)
    if t == "flag":
        return True
    if t in ("picture", "pictures"):
        # Deliberately skipped. A picture field goes through
        # _remotion_stage_photos, which fetches, and this check is about
        # how wide text draws -- not about staging. The look renders its
        # own fallback, identically in all three cases, so it cancels out
        # of the comparison.
        return None
    if t == "lines":
        n = int(spec.get("max") or 48)
        return [shape(n) for _ in range(int(spec.get("max_lines") or 3))]
    if t == "rows":
        cols = spec.get("cols") or {}
        row = {k: _fill(v, shape, small) for k, v in cols.items()}
        return [dict(row) for _ in range(int(spec.get("max_rows") or 3))]
    return None


def cases(rec: dict) -> list[tuple[str, dict]]:
    """("short", ...), ("phrase", ...), ("token", ...) -- short goes first,
    because it is the baseline the other two are judged against."""
    fields = rec.get("fields") or {}
    if not any((s.get("type") in TEXT_TYPES) for s in fields.values()):
        return []
    out = []
    for tag, shape in (("short", _short), ("phrase", _phrase), ("token", _token)):
        content = {}
        for name, spec in fields.items():
            v = _fill(spec, shape, small=(tag == "short"))
            if v is not None:
                content[name] = v
        out.append((tag, content))
    return out


def ink(path: Path) -> tuple[int, int, int, int] | None:
    im = Image.open(path).convert("RGBA")
    return im.getchannel("A").getbbox()


# A pixel or two of antialiasing on a shadow is not an overflow.
TOLERANCE = 3


def outside(bb: tuple[int, int, int, int],
            base: tuple[int, int, int, int] | None) -> list[str]:
    """Where `bb` draws that neither the baseline nor the safe area allows.

    A side is fine if it is inside the safe area OR no further out than
    the short-text render already was. Both are legitimate: the safe area
    is room the design left for text, and the baseline is the design's
    own footprint, which may deliberately bleed to the edge.
    """
    x0, y0, x1, y1 = bb
    bx0, by0, bx1, by1 = base if base else (SAFE_X, SAFE_Y,
                                            FRAME_W - SAFE_X, FRAME_H - SAFE_Y)
    out = []
    if x0 < min(SAFE_X, bx0) - TOLERANCE:
        out.append(f"left to {x0} (allowed {min(SAFE_X, bx0)})")
    if y0 < min(SAFE_Y, by0) - TOLERANCE:
        out.append(f"up to {y0} (allowed {min(SAFE_Y, by0)})")
    if x1 > max(FRAME_W - SAFE_X, bx1) + TOLERANCE:
        out.append(f"right to {x1} (allowed {max(FRAME_W - SAFE_X, bx1)})")
    if y1 > max(FRAME_H - SAFE_Y, by1) + TOLERANCE:
        out.append(f"down to {y1} (allowed {max(FRAME_H - SAFE_Y, by1)})")
    return out


# Which frame to sample. Not one: a look can be mid-transition and draw
# NOTHING at a given instant. RotatingText is the case that proved it --
# six words over four seconds is a 20-frame slot, so the slot boundaries
# land on 0, 20, 40, 60 and frame 60 is exactly the crossfade's zero.
# Sampled there it looks blank, which is a fact about the sample and not
# about the look. These are the same fractions _warm_look_poster uses, and
# for the same reason.
FRAME_FRACS = (0.62, 0.75, 0.5, 0.85, 0.35)


def render(rec: dict, content: dict, out: Path, frac: float) -> None:
    props = app._remotion_look_props(rec, "", None, content)
    props["duration"] = rec["dur"]
    comp = rec.get("composition") or rec["id"]
    last = None
    for _ in range(3):
        try:
            app._render_remotion_still(
                comp, props, out, frame=int(rec["dur"] * 30 * frac))
            return
        except OSError as e:  # the flaky Bad address on pnpm
            last = e
            time.sleep(3)
    raise last  # type: ignore[misc]


def main(argv: list[str]) -> int:
    report = "--report" in argv
    wanted = [a for a in argv if not a.startswith("-")]
    outdir = Path(os.environ.get("FIT_CHECK_DIR") or "/tmp/fit-check")
    outdir.mkdir(parents=True, exist_ok=True)

    recipes = [r for r in app.REMOTION_RECIPES
               if (not wanted or r["id"] in wanted) and cases(r)]
    if wanted:
        missing = set(wanted) - {r["id"] for r in recipes}
        for m in sorted(missing):
            print(f"  ?  {m}: no text field, nothing to fit")

    bad: list[str] = []
    print(f"{len(recipes)} looks with text fields. Long text may not draw "
          f"outside BOTH the short-text footprint and the safe area "
          f"(x {SAFE_X}..{FRAME_W - SAFE_X}, y {SAFE_Y}..{FRAME_H - SAFE_Y}).")
    for rec in recipes:
        base: tuple[int, int, int, int] | None = None
        # The frame the baseline found ink on, reused for the long cases:
        # comparing two different instants of an animation would compare
        # the animation with itself, not short text with long.
        frac = FRAME_FRACS[0]
        for tag, content in cases(rec):
            out = outdir / f"{rec['id']}.{tag}.png"
            tries = FRAME_FRACS if tag == "short" else (frac,)
            bb = None
            failed = None
            for f in tries:
                try:
                    render(rec, content, out, f)
                except Exception as e:  # noqa: BLE001 - report, keep going
                    failed = e
                    break
                bb = ink(out)
                if bb is not None:
                    frac = f
                    break
            if failed is not None:
                print(f"  !! {rec['id']:26s} {tag:6s} render failed: "
                      f"{type(failed).__name__}: {failed}")
                bad.append(f"{rec['id']}/{tag} (render failed)")
                continue
            if bb is None:
                where = ("at any of "
                         f"{', '.join(str(f) for f in tries)} of its duration")
                print(f"  !! {rec['id']:26s} {tag:6s} drew nothing {where}")
                bad.append(f"{rec['id']}/{tag} (blank)")
                continue
            if tag == "short":
                base = bb
                print(f"  --  {rec['id']:26s} {tag:6s} "
                      f"x {bb[0]}..{bb[2]}  y {bb[1]}..{bb[3]}   "
                      f"baseline at frac {frac}")
                continue
            over = outside(bb, base)
            mark = "ok " if not over else "OUT"
            print(f"  {mark} {rec['id']:26s} {tag:6s} "
                  f"x {bb[0]}..{bb[2]}  y {bb[1]}..{bb[3]}"
                  + (f"   grew {', '.join(over)}" if over else ""))
            if over and not report:
                bad.append(f"{rec['id']}/{tag} (grew {'; '.join(over)})")

    if report:
        print("\n--report: measured only, nothing asserted")
        return 0
    if bad:
        print(f"\n{len(bad)} looks grow when the words get long:")
        for b in bad:
            print(f"  - {b}")
        return 1
    print(f"\nall {len(recipes)} looks fit their worst-case text")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
