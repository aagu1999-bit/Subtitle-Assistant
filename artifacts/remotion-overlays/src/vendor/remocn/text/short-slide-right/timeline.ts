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
import { defineTimeline, type TimelineElement } from "../../lib/timeline";

// The line slides in and sharpens as one; its words fade in one after
// another. Frames on the 30 fps scene timeline, after `speed`. The ids are
// public: a saved `timing` prop refers to them.

export type ShortSlideRightElementId = "slide" | `word:${number}`;

export interface ShortSlideRightTimingProps {
  text: string;
  staggerDelay?: number;
}

const STAGGER = 3;
/** The line sharpens over `SLIDE`, travelling for the first `TRAVEL`. */
const SLIDE = 16;
const TRAVEL = 8;
/** Frames a word takes to fade in. */
const WORD_FADE = 6;

export const shortSlideRightTimeline = defineTimeline<
  ShortSlideRightElementId,
  ShortSlideRightTimingProps
>(({ text, staggerDelay = STAGGER }) => [
  {
    id: "slide",
    lane: "Line",
    label: text,
    start: 0,
    length: SLIDE,
    beats: { travel: TRAVEL },
  },
  ...text.split(" ").map(
    (word, i): TimelineElement<ShortSlideRightElementId> => ({
      id: `word:${i}`,
      lane: "Words",
      label: word,
      start: i * staggerDelay,
      length: WORD_FADE,
      follows: i > 0 ? `word:${i - 1}` : undefined,
    }),
  ),
]);
