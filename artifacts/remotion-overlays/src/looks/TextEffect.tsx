import React from "react";
import { AbsoluteFill } from "remotion";
import { withTokens, type Tokens } from "../tokens";
import {
  TEXT_EFFECTS,
  DEFAULT_TEXT_EFFECT,
  TEXT_EFFECT_FONT_FAMILY,
  TEXT_EFFECT_NOWRAP,
  TEXT_EFFECT_TRACKING,
} from "./text-effects";
import { useFittedFontSize, useFittedFontSizeOnLines } from "./fit";

/**
 * One composition, fourteen remocn text animations.
 *
 * The same shape as CaptionTrack and for the same reason: a single
 * registration and a single render path, with the style chosen by a prop.
 *
 * These exist because eleven looks in the picker rendered the literal
 * "WATCH THIS" -- the placeholder from a 25-line in-house sketch. These are
 * remocn's, they take the project's own words, and they draw in the
 * project's own colour.
 *
 * And because they take the project's own words, they have to survive long
 * ones. Measured at the previous fixed `fontSize: 96`, with the longest
 * string the gate allows (48 characters):
 *
 *   phrase, 48 chars      eleven of twelve drew past the safe band,
 *                         most of them to x=0..1080 -- cut at BOTH edges
 *   one 48-char token     all twelve, every one of them edge to edge
 *
 * The padding was already 80px and did nothing at all, for a reason worth
 * writing down: every one of these effects renders its own
 * `position: absolute; inset: 0` div, and for an absolutely positioned
 * element `inset: 0` resolves against its containing block's PADDING box.
 * So the effect's own root covered the full 1080 regardless, the text
 * wrapped at 1080, and the padding was decoration.
 *
 * Hence the relatively-positioned box below. It is what gives the
 * vendored `inset: 0` something the right size to resolve against, and
 * without it fitting cannot work either -- the fitter would be measuring
 * against a width the browser was not using. Measured both ways: with
 * fitting but no box, the 48-character phrase still drew x=1..1040.
 */
export type TextEffectLookProps = Partial<Tokens> & {
  style?: string;
  text?: string;
  fontSize?: number;
  speed?: number;
};

/** The inset of the box the text really lives in. Wider than the safe
 *  band (72), so a title that fits this is inside the safe area too. */
const PAD = 80;
const FRAME_W = 1080;
/** A display title over four lines is still a title; over five it is a
 *  paragraph someone will not read. */
const MAX_LINES = 4;

export const TextEffectLook: React.FC<TextEffectLookProps> = ({
  style,
  text,
  fontSize = 96,
  speed,
  ...tokenProps
}) => {
  const t = withTokens(tokenProps);
  // An unknown id draws in the default rather than a blank frame: the words
  // in the wrong animation still carry the message.
  const id = style ?? DEFAULT_TEXT_EFFECT;
  const Effect = TEXT_EFFECTS[id] ?? TEXT_EFFECTS[DEFAULT_TEXT_EFFECT];

  const drawn = text && text.trim() ? text : "Your words here";
  const boxWidth = Math.max(1, FRAME_W - PAD * 2);
  const letterSpacing = TEXT_EFFECT_TRACKING[id];
  // The webfont gate is not needed here: these draw in the platform sans
  // the fallback chain resolves to -- there is no --font-geist-sans in this
  // project -- so the family measured is the family drawn, from frame one.
  const fit = {
    text: drawn,
    withinWidth: boxWidth,
    maxFontSize: fontSize,
    fontFamily: TEXT_EFFECT_FONT_FAMILY,
    fontWeight: 700,
    letterSpacing,
  };
  // Two of the twelve cannot wrap, so for those the whole string has to
  // fit on one line. The rest wrap, and are fitted into MAX_LINES.
  const onOneLine = TEXT_EFFECT_NOWRAP.has(id);
  const oneLineSize = useFittedFontSize(fit);
  const wrappedSize = useFittedFontSizeOnLines({ ...fit, maxLines: MAX_LINES });
  const fitted = onOneLine ? oneLineSize : wrappedSize;

  return (
    <AbsoluteFill
      style={{
        ["--brand" as string]: t.brandColor,
        ["--accent" as string]: t.accentColor,
        ["--ink" as string]: t.inkColor,
        background: "transparent",
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      {/* `position: relative` is the load-bearing part: it makes THIS the
          containing block for the effect's own `inset: 0` root, so the
          text wraps at boxWidth instead of at the full frame. */}
      <div
        style={{
          position: "relative",
          width: boxWidth,
          height: "100%",
        }}
      >
        <Effect
          text={drawn}
          fontSize={fitted}
          color={t.inkColor}
          speed={speed}
        />
      </div>
    </AbsoluteFill>
  );
};
