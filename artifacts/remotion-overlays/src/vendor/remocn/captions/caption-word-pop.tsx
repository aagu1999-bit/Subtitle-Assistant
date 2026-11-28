"use client";

/* Vendored from https://github.com/Remocn/remocn (MIT).
 *
 * MIT License, Copyright (c) 2026 Remocn. The licence requires the notice to
 * travel with the code: the full text is in src/vendor/remocn/LICENSE.
 *
 * Not installed with the shadcn CLI: remocn.dev is unreachable from this
 * build environment (the egress proxy refuses it), so these files came from
 * raw.githubusercontent.com. The ONLY edit is the import paths -- remocn
 * ships "@/lib/..." aliases and this project has no "@/" alias, so they are
 * rewritten relative. Nothing else is changed, so updating is a re-download
 * plus the same rewrite.
 */
import { type ForwardedRef, Fragment, forwardRef } from "react";
import {
  Interactive,
  type InteractiveTransformProps,
  interpolate,
  spring,
} from "remotion";
import {
  type CaptionBaseProps,
  DEFAULT_HOLD_MS,
  getExitWindowMs,
  groupCaptionWords,
  useCaptions,
} from "../lib/caption-core";
import { useSceneConfig } from "../lib/frame-rate";
import { useGlide } from "../lib/glide";

export interface CaptionWordPopProps extends CaptionBaseProps {
  popScale?: number;
  shadow?: boolean;
}

const FADE_MS = 50;
const EXIT_MS = 180;
const LEGIBILITY_SHADOW =
  "0 2px 3px rgba(0, 0, 0, 0.5), 0 4px 16px rgba(0, 0, 0, 0.35)";

const POP_SPRING = { damping: 11, stiffness: 240, mass: 0.6 };

const clamp = {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
} as const;

function CaptionWordPopContent(
  {
    captions,
    combineTokensWithinMilliseconds = 0,
    holdMs = DEFAULT_HOLD_MS,
    fontSize = 96,
    fontWeight = 800,
    color = "#ffffff",
    popScale = 0.6,
    shadow = true,
    className,
    style,
  }: CaptionWordPopProps & InteractiveTransformProps,
  ref: ForwardedRef<HTMLDivElement>,
) {
  const glide = useGlide();
  const { fps } = useSceneConfig();
  const state = useCaptions({
    captions,
    combineTokensWithinMilliseconds,
    holdMs,
  });
  if (!state) return <div ref={ref} style={style} />;

  const since = (state.sinceStartMs / 1000) * fps;
  const scaleAt = (f: number) =>
    popScale + (1 - popScale) * spring({ frame: f, fps, config: POP_SPRING });
  // The pop overshoots and its tail never quite lands, so it counts as moving
  // while a baseline a line or so off the centre still shifts by a thousandth
  // of a pixel; only vertical travel snaps.
  const reach = fontSize * 1.5;
  const step = (a: number, b: number) =>
    Math.abs(scaleAt(a) - scaleAt(b)) * reach > 1e-3;
  const moving = step(since + 1, since) || step(since, since - 1);
  const fadeIn = state.previous
    ? 1
    : interpolate(state.sinceStartMs, [0, FADE_MS], [0, 1], clamp);
  const exit = state.endsInSilence
    ? interpolate(
        state.untilEndMs,
        [0, getExitWindowMs(state, EXIT_MS)],
        [0, 1],
        clamp,
      )
    : 1;

  return (
    <div ref={ref} style={style}>
      <div
        className={className}
        style={{
          fontSize,
          fontWeight,
          color,
          lineHeight: 1.1,
          textAlign: "center",
          opacity: Math.min(fadeIn, exit),
          transform: `scale(${scaleAt(since)})${glide(moving)}`,
          textShadow: shadow ? LEGIBILITY_SHADOW : undefined,
        }}
      >
        {groupCaptionWords(state.tokens).map((word, w) => (
          <Fragment key={`${state.pageIndex}-${word[0].index}`}>
            {w > 0 && " "}
            <span style={{ display: "inline-block", whiteSpace: "nowrap" }}>
              {word.map(({ index, token }) => (
                <span key={index}>{token.text}</span>
              ))}
            </span>
          </Fragment>
        ))}
      </div>
    </div>
  );
}

export const CaptionWordPop = Interactive.create({
  Component: forwardRef(CaptionWordPopContent),
  componentName: "<CaptionWordPop>",
  layout: "none",
  schema: Interactive.captionsSchema,
});
