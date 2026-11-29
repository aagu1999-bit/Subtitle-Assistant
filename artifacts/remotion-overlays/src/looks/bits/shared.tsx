import { TOKENS } from "../../tokens";
import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { SAFE_X, useFittedFontSize, useFittedFontSizeOnLines, wrapStyle } from "../fit";

// From ../../tokens, the one place the brand is declared on this side.
// These were literals, so a project that set a pink highlight got pink
// devices and gold Bits in the same video.
export const GOLD = TOKENS.brandColor;
export const MINT = "#00FF88";      // decorative, not settable
export const CYAN = TOKENS.accentColor;
export const FONT = "Inter, Anton, system-ui, sans-serif";

export const BitsStage: React.FC<{
  children: React.ReactNode;
  opaque?: boolean;
}> = ({ children, opaque }) => (
  <AbsoluteFill
    style={{
      background: opaque ? "#07070c" : "transparent",
      alignItems: "center",
      justifyContent: "center",
      fontFamily: FONT,
      overflow: "hidden",
    }}
  >
    {children}
  </AbsoluteFill>
);

/**
 * A keyframe ramp that cannot outgrow its slot.
 *
 * A look that divides its duration by a CONTENT-DEPENDENT count has a
 * slot whose length the user decides. Fixed ramps then meet in the
 * middle and the keyframes stop increasing, which Remotion does not
 * tolerate: "inputRange must be strictly monotonically increasing".
 *
 * That is not a layout nit, it is a failed render, and it shipped --
 * RotatingText with six words over four seconds is a 20-frame slot, so
 * `[0, 10, slot - 10, slot]` became `[0, 10, 10, 20]`. Six words was
 * always reachable. Use this for any ramp measured against a slot.
 */
export const slotRamp = (frames: number, slot: number): number =>
  Math.max(1, Math.min(frames, slot / 3));

export const useClock = () => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  return { frame, fps, durationInFrames };
};

/** The frame, less the safe band on each side. Was `maxWidth: 960`, which
 *  is 24px wider than the safe area on each side, and did nothing at all
 *  for a single unbroken token because CSS will not break one by default. */
const TITLE_W = 1080 - SAFE_X * 2;

export const GoldTitle: React.FC<{
  children: React.ReactNode;
  color?: string;
  style?: React.CSSProperties;
  /**
   * The plain text, for measuring.
   *
   * `children` cannot be measured: half of these looks pass JSX -- one
   * span per character for the blur and scramble effects, layered copies
   * for the glitch -- so there is no string to hand to fitText. The
   * caller always has it, so it passes it here, and children stay
   * whatever they were.
   *
   * Omit it and nothing is fitted, which is the honest default: a title
   * with no measurable text should not be silently resized.
   */
  fit?: string;
  /** A title over three lines is not a title. */
  maxLines?: number;
  /**
   * How far past its own glyphs this effect PAINTS, in px each side.
   *
   * Measured: BlurText fitted correctly and still drew 8px outside the
   * safe band, because it animates `filter: blur(14px)` and a blur
   * spreads the painted area well beyond the character box. Fitting
   * cannot see that -- it measures glyphs -- so the effect declares it
   * and the box shrinks to leave the halo room.
   */
  bleed?: number;
}> = ({ children, color = GOLD, style, fit, maxLines = 3, bleed = 0 }) => {
  const boxWidth = Math.max(1, TITLE_W - bleed * 2);
  // The size and family this title actually draws at. Several callers
  // override both -- 120px for the counter, monospace for the typewriter
  // and the two scramble effects -- and measuring in the wrong one is how
  // a fitter reports a size that still overflows.
  const maxFontSize =
    typeof style?.fontSize === "number" ? style.fontSize : 72;
  const fontFamily =
    typeof style?.fontFamily === "string" ? style.fontFamily : FONT;
  const letterSpacing =
    typeof style?.letterSpacing === "number"
      ? `${style.letterSpacing}px`
      : typeof style?.letterSpacing === "string"
        ? style.letterSpacing
        : "-1.2px";
  const args = {
    text: fit ?? "",
    withinWidth: boxWidth,
    maxFontSize,
    fontFamily,
    fontWeight: 800,
    letterSpacing,
  };
  const oneLine = useFittedFontSize(args);
  const wrapped = useFittedFontSizeOnLines({ ...args, maxLines });
  // A number never wraps well, so the counter fits on one line.
  const fitted = maxLines <= 1 ? oneLine : wrapped;

  return (
    <div
      style={{
        color,
        fontWeight: 800,
        letterSpacing: -1.2,
        textAlign: "center",
        lineHeight: 1.05,
        // No clamp: wrapStyle's line clamp would CLIP a title, and losing
        // the end of someone's words is worse than a smaller font. The
        // maxWidth plus `overflowWrap: anywhere` is what guarantees
        // containment; the fitting is what stops it needing six lines.
        ...wrapStyle(),
        maxWidth: boxWidth,
        ...style,
        fontSize: fit ? fitted : maxFontSize,
      }}
    >
      {children}
    </div>
  );
};

export type BitsTextProps = { text?: string; color?: string; duration?: number };
export type BitsCountProps = { to?: number; color?: string; duration?: number };
export type BitsWordsProps = { words?: string[]; color?: string; duration?: number };
export type BitsCardProps = {
  labels?: string[];
  text?: string;
  duration?: number;
  /** Named content, when the recipe declares `fields` and the model fills them.
   *  Anything absent is simply not drawn -- never substituted. */
  name?: string;
  handle?: string;
  views?: string;
  likes?: string;
  avatar?: string;
};
