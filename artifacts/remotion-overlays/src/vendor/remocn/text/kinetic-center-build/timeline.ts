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

// When each word comes in at the right of the line, pushing the words
// before it left so the line stays centered. Frames on the 30 fps scene
// timeline, after `speed`. The ids are public: a saved `timing` prop refers
// to them.

export type KineticCenterBuildElementId = `word:${number}`;

export interface KineticCenterBuildTimingProps {
  text: string;
}

/** Frames the first word takes to come in, alone in the center. */
const FIRST = 10;
/** Frames every later word takes, while it pushes the line left. */
const PUSH = 13;
/** Frames the slide itself takes, from the start of a word. */
const TRAVEL = 7;

/** The words of the line, split on spaces. */
export function wordsOf(text: string) {
  return text.split(" ");
}

// Each word follows the one before it; the earlier words slide left over
// the next word's travel beat and blur over its whole length.
export const kineticCenterBuildTimeline = defineTimeline<
  KineticCenterBuildElementId,
  KineticCenterBuildTimingProps
>(({ text }) =>
  wordsOf(text).map((word, j) => ({
    id: `word:${j}`,
    lane: "Words",
    label: word,
    start: j === 0 ? 0 : FIRST + (j - 1) * PUSH,
    length: j === 0 ? FIRST : PUSH,
    follows: j > 0 ? `word:${j - 1}` : undefined,
    beats: { travel: TRAVEL },
  })),
);
