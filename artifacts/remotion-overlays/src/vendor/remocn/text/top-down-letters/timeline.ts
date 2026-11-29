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
import { defineTimeline } from "../../lib/timeline";

// When each letter drops in. Frames on the 30 fps scene timeline, after
// `speed`. The ids are public: a saved `timing` prop refers to them.

export type TopDownLettersElementId = `char:${number}`;

export interface TopDownLettersTimingProps {
  text: string;
  staggerDelay?: number;
}

const STAGGER = 3;
/** Frames a letter takes to fade in; it travels for the first `travel`. */
const FADE = 12;
const TRAVEL = 7;

export const topDownLettersTimeline = defineTimeline<
  TopDownLettersElementId,
  TopDownLettersTimingProps
>(({ text, staggerDelay = STAGGER }) =>
  Array.from(text).map((char, i) => ({
    id: `char:${i}`,
    lane: "Letters",
    label: char,
    start: i * staggerDelay,
    length: FADE,
    follows: i > 0 ? `char:${i - 1}` : undefined,
    beats: { travel: TRAVEL },
  })),
);
