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

// When each word drops in above the line, pushing the words before it down.
// Frames on the 30 fps scene timeline, after `speed`. The ids are public: a
// saved `timing` prop refers to them.

export type ShortSlideDownElementId = `word:${number}`;

export interface ShortSlideDownTimingProps {
  text: string;
}

/** The first word settles in `FIRST`; each later word pushes in `PUSH`. */
const FIRST = 11;
const PUSH = 15;
/** A word travels into place over its first `TRAVEL` frames. */
const TRAVEL = 8;

// `word:<j>` is word j's entry and, for the words before it, the push down.
export const shortSlideDownTimeline = defineTimeline<
  ShortSlideDownElementId,
  ShortSlideDownTimingProps
>(({ text }) =>
  text.split(" ").map((word, j) => ({
    id: `word:${j}`,
    lane: "Words",
    label: word,
    start: j === 0 ? 0 : FIRST + (j - 1) * PUSH,
    length: j === 0 ? FIRST : PUSH,
    follows: j > 0 ? `word:${j - 1}` : undefined,
    beats: { travel: TRAVEL },
  })),
);
