import { TOKENS } from "../tokens";
import { SAFE_X, useFittedFontSizeOnLines } from "./fit";
import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";

const FONT = "Inter, Anton, sans-serif";
const MAX_FONT_SIZE = 72;
/** Padding works here, unlike in TextEffect: these spans are flex ITEMS of
 *  the AbsoluteFill, laid out in its content box, not absolutely
 *  positioned children resolving `inset: 0` against its padding box. */
const PAD = SAFE_X;

/** Bits-style split title, driven by time instead of scroll/hover. */
export const SplitTextLook: React.FC<{ text?: string; color?: string }> = ({
  text = "WATCH THIS",
  color = TOKENS.brandColor,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const chars = Array.from(text);
  // One inline-block per character, so the browser wraps between letters
  // and nothing keeps a long word together -- but at a fixed 72px a long
  // title still filled the frame edge to edge. Fitted across three lines,
  // measured per word as well, since a single long token cannot wrap.
  const fontSize = useFittedFontSizeOnLines({
    text,
    withinWidth: 1080 - PAD * 2,
    maxLines: 3,
    maxFontSize: MAX_FONT_SIZE,
    fontFamily: FONT,
    fontWeight: 800,
    letterSpacing: "-1px",
  });
  return (
    <AbsoluteFill style={{
      background: "transparent",
      alignItems: "center",
      justifyContent: "center",
      flexDirection: "row",
      flexWrap: "wrap",
      fontFamily: FONT,
      fontWeight: 800,
      fontSize,
      letterSpacing: -1,
      color,
      padding: `0 ${PAD}px`,
    }}>
      {chars.map((ch, i) => {
        const t0 = i * 2;
        const y = interpolate(frame, [t0, t0 + fps * 0.35], [40, 0], {
          extrapolateLeft: "clamp", extrapolateRight: "clamp",
        });
        const op = interpolate(frame, [t0, t0 + fps * 0.25], [0, 1], {
          extrapolateLeft: "clamp", extrapolateRight: "clamp",
        });
        return (
          <span key={i} style={{
            display: "inline-block",
            transform: `translateY(${y}px)`,
            opacity: op,
            whiteSpace: ch === " " ? "pre" : undefined,
          }}>{ch === " " ? "\u00a0" : ch}</span>
        );
      })}
    </AbsoluteFill>
  );
};
