import React, { useEffect, useMemo, useState } from "react";
import { cancelRender } from "remotion";
import { fitText, fitTextOnNLines } from "@remotion/layout-utils";
import type { TextTransform } from "@remotion/layout-utils";

/**
 * Text that fits, instead of text that is cut.
 *
 * Parameterising a look is only half the job. The moment a real name is
 * longer than the demo one it replaced, it runs off the frame -- measured,
 * not assumed:
 *
 *     NameLowerThird "Founder"                              235px wide
 *     NameLowerThird "Chief Operating Officer and Head of
 *                     Partnerships"                        to x=1080
 *
 * cut mid-word at the exact frame edge. Across the catalogue the habit was
 * to clip: seven `whiteSpace: nowrap`, four `textOverflow`, seven
 * `overflow: hidden`, and no `overflowWrap` anywhere, so a single long
 * token could not even break.
 *
 * `fitText` from @remotion/layout-utils is the right tool, already a
 * dependency, and was already used by the two caption Elements -- two of
 * about sixty. This is that, in one place, for everything else.
 *
 * Two traps, both paid for here:
 *
 * 1. Measuring BEFORE the webfont has loaded gives the fallback font's
 *    metrics. `useFontReady` is the gate, and a look that fits must pass
 *    the family loadFont() RETURNED, not the literal name.
 * 2. `fitText` measures the text alone. It does not know about the CSS
 *    around it, so every property that changes the drawn width has to be
 *    handed over explicitly. NameLowerThird overflowed its plate by
 *    exactly 48px on a 48-character title, and by 38px on a 38-character
 *    word: `letterSpacing: 1` adding one pixel per character, unmeasured.
 *    `textTransform: 'uppercase'` is the same bug in waiting -- caps are
 *    wider than the lowercase string that was measured.
 */

/**
 * True once the webfont is really loaded.
 *
 * @remotion/google-fonts' loadFont() returns { fontFamily, waitUntilDone }.
 * Discard them and use the plain name, as most of this catalogue did, and
 * any measurement taken before the font arrives is wrong.
 */
export const useFontReady = (waitUntilDone: () => Promise<unknown>): boolean => {
  const [ready, setReady] = useState(false);
  useEffect(() => {
    waitUntilDone()
      .then(() => setReady(true))
      .catch((e) => cancelRender(e instanceof Error ? e : new Error(String(e))));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return ready;
};

/** 1080x1920 is the frame. Nothing user-supplied is placed hard against
 *  the edge: a phone's own UI overlaps the outer band, and a caption
 *  touching the boundary reads as broken even when it is complete. */
export const SAFE_X = 72;
export const SAFE_Y = 120;

export const safeWidth = (frameWidth: number, inset = SAFE_X): number =>
  Math.max(1, frameWidth - inset * 2);

type FitArgs = {
  readonly text: string;
  /** The box the text has to live in, in px. */
  readonly withinWidth: number;
  /** Never grow past this -- the look's designed size. */
  readonly maxFontSize: number;
  readonly fontFamily: string;
  readonly fontWeight?: number | string;
  /** Floor, so a very long string becomes small but never unreadable.
   *  Below this, wrap or truncate instead of shrinking further. */
  readonly minFontSize?: number;
  /** From useFontReady. While false the measurement would use the
   *  fallback font's metrics, so the caller must not draw yet. */
  readonly fontReady?: boolean;
  /** EXACTLY as the element's CSS sets it, e.g. '1px'. fitText cannot see
   *  the style, and a pixel per character is a whole word on a long one. */
  readonly letterSpacing?: string;
  /** Likewise: measuring 'hello' and drawing 'HELLO' underestimates. */
  readonly textTransform?: TextTransform;
};

/**
 * The largest size at or below `maxFontSize` that fits `text` in
 * `withinWidth` -- measuring the whole string AND each word separately.
 *
 * The per-word pass is what handles the case a line-break cannot:
 * "Bartholomew-Oyelaran-Fitzgerald" is one token, so wrapping does nothing
 * and only a smaller size keeps it inside the box.
 */
export const useFittedFontSize = ({
  text,
  withinWidth,
  maxFontSize,
  fontFamily,
  fontWeight = 400,
  minFontSize = 12,
  fontReady = true,
  letterSpacing,
  textTransform,
}: FitArgs): number =>
  useMemo(() => {
    const clean = (text ?? "").trim();
    if (!clean || withinWidth <= 0 || !fontReady) return maxFontSize;
    const measure = (t: string) =>
      fitText({
        text: t,
        withinWidth,
        fontFamily,
        fontWeight,
        letterSpacing,
        textTransform,
        validateFontIsLoaded: false,
      }).fontSize;
    const words = clean.split(/\s+/).filter(Boolean);
    const fitted = Math.min(
      maxFontSize,
      measure(clean),
      ...words.map(measure),
    );
    return Math.max(minFontSize, fitted);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text, withinWidth, maxFontSize, fontFamily, fontWeight, minFontSize,
      fontReady, letterSpacing, textTransform]);

/**
 * The same, for a slot that is ALLOWED to wrap.
 *
 * `useFittedFontSize` puts the whole string on one line, which is right
 * for a name plate and badly wrong for a display title: forcing a
 * 50-character sentence onto one line shrinks it to nothing when it was
 * always going to wrap onto three. So this fits it IN `maxLines` instead,
 * and separately makes sure no single word is wider than the box --
 * because wrapping cannot help an unbroken token, and fitTextOnNLines
 * will happily report a size for a word it cannot break.
 */
export const useFittedFontSizeOnLines = ({
  text,
  withinWidth,
  maxLines,
  maxFontSize,
  fontFamily,
  fontWeight = 400,
  minFontSize = 12,
  fontReady = true,
  letterSpacing,
  textTransform,
}: FitArgs & { readonly maxLines: number }): number =>
  useMemo(() => {
    const clean = (text ?? "").trim();
    if (!clean || withinWidth <= 0 || maxLines <= 0 || !fontReady) {
      return maxFontSize;
    }
    const common = {
      fontFamily,
      fontWeight,
      letterSpacing,
      textTransform,
      validateFontIsLoaded: false,
    } as const;
    const wrapped = fitTextOnNLines({
      ...common,
      text: clean,
      maxLines,
      maxBoxWidth: withinWidth,
      maxFontSize,
    }).fontSize;
    const words = clean.split(/\s+/).filter(Boolean);
    const perWord = words.map(
      (w) => fitText({ ...common, text: w, withinWidth }).fontSize,
    );
    return Math.max(minFontSize, Math.min(maxFontSize, wrapped, ...perWord));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text, withinWidth, maxLines, maxFontSize, fontFamily, fontWeight,
      minFontSize, fontReady, letterSpacing, textTransform]);

/**
 * For slots that are genuinely multi-line -- a bio, a comment. Wrapping is
 * the right answer there, but CSS will not break an over-long token on its
 * own, so `anywhere` is the part that matters.
 */
export const wrapStyle = (lines?: number): React.CSSProperties => ({
  overflowWrap: "anywhere",
  wordBreak: "break-word",
  ...(lines
    ? {
        display: "-webkit-box",
        WebkitBoxOrient: "vertical" as const,
        WebkitLineClamp: lines,
        overflow: "hidden",
      }
    : {}),
});

/**
 * A div whose font size fits its text in `withinWidth`.
 *
 * The hooks above are the right shape when a component already computes a
 * size and threads it somewhere specific. This is for the opposite case:
 * `bits/cards.tsx` alone draws user text at a fixed size in twelve
 * places, inside cards of fixed width, and twelve copies of a three-line
 * hook call is how a rule stops being followed. One element per slot.
 *
 * Defaults to wrapping within `maxLines`, which is what a card wants; pass
 * maxLines={1} for a slot that must stay on one line.
 */
export const FitText: React.FC<{
  readonly children?: string;
  readonly text?: string;
  /** The box, in px. For a card, its width MINUS its padding. */
  readonly withinWidth: number;
  /** The look's designed size -- never grown past. */
  readonly maxFontSize: number;
  readonly maxLines?: number;
  readonly fontFamily: string;
  readonly fontWeight?: number | string;
  readonly minFontSize?: number;
  readonly fontReady?: boolean;
  readonly letterSpacing?: string;
  readonly textTransform?: TextTransform;
  readonly style?: React.CSSProperties;
}> = ({
  children,
  text,
  withinWidth,
  maxFontSize,
  maxLines = 2,
  fontFamily,
  fontWeight = 400,
  minFontSize = 12,
  fontReady = true,
  letterSpacing,
  textTransform,
  style,
}) => {
  const value = text ?? children ?? "";
  const args = {
    text: value,
    withinWidth,
    maxFontSize,
    fontFamily,
    fontWeight,
    minFontSize,
    fontReady,
    letterSpacing,
    textTransform,
  };
  // Both hooks run unconditionally -- they are hooks, so they must.
  const oneLine = useFittedFontSize(args);
  const wrapped = useFittedFontSizeOnLines({ ...args, maxLines });
  return (
    <div
      style={{
        fontSize: maxLines <= 1 ? oneLine : wrapped,
        ...(maxLines <= 1
          ? { whiteSpace: "nowrap" as const }
          : wrapStyle(maxLines)),
        ...style,
      }}
    >
      {value}
    </div>
  );
};
