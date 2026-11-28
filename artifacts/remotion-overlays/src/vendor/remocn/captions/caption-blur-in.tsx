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
  Easing,
  Interactive,
  type InteractiveTransformProps,
  interpolate,
} from "remotion";
import {
  type CaptionBaseProps,
  DEFAULT_HOLD_MS,
  getExitWindowMs,
  groupCaptionWords,
  useCaptions,
} from "../lib/caption-core";

export interface CaptionBlurInProps extends CaptionBaseProps {
  blur?: number;
  shadow?: boolean;
}

const EXIT_MS = 220;
const RESOLVE_MS = 220;
const LEGIBILITY_SHADOW =
  "0 2px 3px rgba(0, 0, 0, 0.5), 0 4px 16px rgba(0, 0, 0, 0.35)";

const resolveEasing = Easing.bezier(0.25, 0.6, 0.3, 1);

function CaptionBlurInContent(
  {
    captions,
    combineTokensWithinMilliseconds = 1200,
    holdMs = DEFAULT_HOLD_MS,
    fontSize = 64,
    fontWeight = 800,
    color = "#ffffff",
    blur = 12,
    shadow = true,
    className,
    style,
  }: CaptionBlurInProps & InteractiveTransformProps,
  ref: ForwardedRef<HTMLDivElement>,
) {
  const state = useCaptions({
    captions,
    combineTokensWithinMilliseconds,
    holdMs,
  });
  if (!state) return <div ref={ref} style={style} />;

  const exit = state.endsInSilence
    ? interpolate(
        state.untilEndMs,
        [0, getExitWindowMs(state, EXIT_MS)],
        [0, 1],
        {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        },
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
          lineHeight: 1.2,
          textAlign: "center",
          opacity: exit,
        }}
      >
        {groupCaptionWords(state.tokens).map((word, w) => (
          <Fragment key={`${state.pageIndex}-${word[0].index}`}>
            {w > 0 && " "}
            <span style={{ display: "inline-block", whiteSpace: "nowrap" }}>
              {word.map(({ index, token }) => {
                const sinceMs = state.timeMs - token.fromMs;
                const p =
                  sinceMs < 0
                    ? 0
                    : interpolate(sinceMs, [0, RESOLVE_MS], [0, 1], {
                        easing: resolveEasing,
                        extrapolateLeft: "clamp",
                        extrapolateRight: "clamp",
                      });
                const radius = (1 - p) * blur;
                return (
                  <span
                    key={index}
                    style={{
                      display: "inline-block",
                      opacity: p,
                      filter: radius > 0.01 ? `blur(${radius}px)` : undefined,
                      textShadow: shadow ? LEGIBILITY_SHADOW : undefined,
                    }}
                  >
                    {token.text}
                  </span>
                );
              })}
            </span>
          </Fragment>
        ))}
      </div>
    </div>
  );
}

export const CaptionBlurIn = Interactive.create({
  Component: forwardRef(CaptionBlurInContent),
  componentName: "<CaptionBlurIn>",
  layout: "none",
  schema: Interactive.captionsSchema,
});
