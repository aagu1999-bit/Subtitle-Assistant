import React from "react";
import { AbsoluteFill } from "remotion";
import type { Caption } from "@remotion/captions";
import { loadFont as loadAnton } from "@remotion/google-fonts/Anton";
import { loadFont as loadDMSans } from "@remotion/google-fonts/DMSans";
import { loadFont as loadMontserrat } from "@remotion/google-fonts/Montserrat";
import { loadFont as loadInter } from "@remotion/google-fonts/Inter";
import { withTokens, type Tokens } from "../tokens";

/* The caption styles load no font of their own -- they draw in whatever the
 * surrounding CSS gives them, and with nothing loaded that is the browser's
 * default serif. These have to be static imports because the bundler cannot
 * follow a dynamic one, so a project font outside this set falls back to
 * Anton rather than silently rendering in Times. */
const FONTS: Record<string, () => { fontFamily: string }> = {
  Anton: loadAnton,
  "DM Sans": loadDMSans,
  Montserrat: loadMontserrat,
  Inter: loadInter,
};

const captionFont = (name: string): string =>
  (FONTS[name] ?? loadAnton)().fontFamily;
import {
  CAPTION_STYLES,
  DEFAULT_CAPTION_STYLE,
  type CaptionStyleId,
} from "./caption-styles";

/**
 * One composition, thirty-one caption styles.
 *
 * Not a "look" in the sense the rest of src/looks uses the word: a look is a
 * few seconds of overlay dropped somewhere on the timeline, and this spans
 * the clip. That difference is the point. The two caption looks this app
 * already had take a list of words and spread the timings evenly across the
 * clip, because a look is built before placement decides where it lands, so
 * there is no "what was said at this moment" to read. A track covers the
 * same range as the words it draws, so its timings are the real ones.
 *
 * One composition rather than thirty-one: a single registration, a single
 * render path, and _remotion_look_props already knows how to supply the
 * project's brand, accent, ink and font to a composition.
 */
export type CaptionTrackProps = Partial<Tokens> & {
  /** A key of CAPTION_STYLES. Unknown ids fall back to plain subtitles. */
  style?: string;
  captions?: readonly Caption[];
  /** Words a style should emphasise -- marker, stamp and stack use it. */
  keywords?: string[];
  /** A word -> emoji map, not a single emoji. */
  emoji?: Record<string, string>;
  speakerColors?: Record<string, string>;
  fontSize?: number;
  fontWeight?: number;
  /** How far apart two words may be and still share a page, in ms. */
  combineTokensWithinMilliseconds?: number;
  holdMs?: number;
};

export const CaptionTrack: React.FC<CaptionTrackProps> = ({
  style,
  captions,
  keywords,
  emoji,
  speakerColors,
  fontSize = 84,
  fontWeight = 800,
  combineTokensWithinMilliseconds = 800,
  holdMs,
  ...tokenProps
}) => {
  const t = withTokens(tokenProps);
  // displayFont, not uiFont: tokens.py reserves the display face for
  // "anything big enough to read as a shape", which is exactly a caption.
  const fontFamily = captionFont(t.displayFont);
  // A bad id must not produce a blank frame: readable captions in the wrong
  // style still carry the words, which is the whole job.
  const id = (style ?? DEFAULT_CAPTION_STYLE) as CaptionStyleId;
  const Style = CAPTION_STYLES[id] ?? CAPTION_STYLES[DEFAULT_CAPTION_STYLE];

  return (
    <AbsoluteFill
      style={{
        ["--brand" as string]: t.brandColor,
        ["--accent" as string]: t.accentColor,
        ["--ink" as string]: t.inkColor,
        ["--surface" as string]: t.surfaceColor,
        background: "transparent",
        justifyContent: "flex-end",
        paddingBottom: 260,
        fontFamily,
      }}
    >
      <Style
        captions={(captions ?? []) as Caption[]}
        combineTokensWithinMilliseconds={combineTokensWithinMilliseconds}
        holdMs={holdMs}
        fontSize={fontSize}
        fontWeight={fontWeight}
        color={t.inkColor}
        activeColor={t.brandColor}
        keywords={keywords}
        emoji={emoji}
        speakerColors={speakerColors}
      />
    </AbsoluteFill>
  );
};
