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
import { Easing, interpolate } from "remotion";
import { useSceneConfig, useSceneFrame } from "../../lib/frame-rate";
import { useGlide } from "../../lib/glide";
import { type Timing, useTimeline } from "../../lib/timeline";
import {
  type PerCharacterRiseElementId,
  perCharacterRiseTimeline,
} from "./timeline";

export interface PerCharacterRiseProps {
  text: string;
  distance?: number;
  fontSize?: number;
  color?: string;
  fontWeight?: number;
  speed?: number;
  className?: string;
  /**
   * Moves, trims or stretches single letters, by the ids in `./timeline`.
   * Frames on the scene timeline, after `speed`.
   */
  timing?: Timing<PerCharacterRiseElementId>;
}

// Chrome parks a glyph raster on a whole pixel vertically for as long as the
// matrix is axis-aligned, so a rising letter lands on whole pixels and its
// steps come out uneven. Each letter's transform is marked so it leans off
// that grid while it rises.

export function PerCharacterRise(props: PerCharacterRiseProps) {
  const {
    text,
    distance = 32,
    fontSize = 72,
    color = "#171717",
    fontWeight = 600,
    speed = 1,
    className,
    timing,
  } = props;
  const glide = useGlide();
  const frame = useSceneFrame() * speed;
  const { durationInFrames } = useSceneConfig();
  const tl = useTimeline(
    perCharacterRiseTimeline,
    props,
    durationInFrames * speed,
    timing,
  );

  const chars = Array.from(text);

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        background: "transparent",
      }}
    >
      <span
        className={className}
        style={{
          fontSize,
          fontWeight,
          color,
          letterSpacing: "-0.05em",
          fontFamily:
            "var(--font-geist-sans), -apple-system, BlinkMacSystemFont, sans-serif",
        }}
      >
        {chars.map((char, i) => {
          const letter = tl.get(`char:${i}`);
          const local = frame - letter.start;
          const charDurationFrames = letter.length;
          const charTravelFrames = letter.beat("travel");
          const easing = Easing.bezier(0.2, 0.8, 0.2, 1);
          const travelEasing = Easing.bezier(0.2, 0.8, 0.6, 0.85);
          const opacity = interpolate(local, [0, charDurationFrames], [0, 1], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
            easing,
          });
          const y = interpolate(local, [0, charTravelFrames], [distance, 0], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
            easing: travelEasing,
          });
          return (
            <span
              key={i}
              style={{
                display: "inline-block",
                whiteSpace: "pre",
                backfaceVisibility: "hidden",
                transformOrigin: "50% 55%",
                opacity,
                transform: `translateY(${y}px)${glide(
                  local >= 0 && local < charTravelFrames,
                )}`,
              }}
            >
              {char}
            </span>
          );
        })}
      </span>
    </div>
  );
}
