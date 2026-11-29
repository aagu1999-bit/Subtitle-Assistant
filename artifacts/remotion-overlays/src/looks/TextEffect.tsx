import React from "react";
import { AbsoluteFill } from "remotion";
import { withTokens, type Tokens } from "../tokens";
import {
  TEXT_EFFECTS,
  DEFAULT_TEXT_EFFECT,
} from "./text-effects";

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
 */
export type TextEffectLookProps = Partial<Tokens> & {
  style?: string;
  text?: string;
  fontSize?: number;
  speed?: number;
};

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
  const Effect =
    TEXT_EFFECTS[style ?? DEFAULT_TEXT_EFFECT] ??
    TEXT_EFFECTS[DEFAULT_TEXT_EFFECT];

  return (
    <AbsoluteFill
      style={{
        ["--brand" as string]: t.brandColor,
        ["--accent" as string]: t.accentColor,
        ["--ink" as string]: t.inkColor,
        background: "transparent",
        alignItems: "center",
        justifyContent: "center",
        padding: 80,
      }}
    >
      <Effect
        text={text && text.trim() ? text : "Your words here"}
        fontSize={fontSize}
        color={t.inkColor}
        speed={speed}
      />
    </AbsoluteFill>
  );
};
