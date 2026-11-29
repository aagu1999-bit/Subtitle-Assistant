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

// When each letter comes out of the blur. Frames on the 30 fps scene timeline,
// after `speed`. The ids are public: a saved `timing` prop refers to them.

export type SoftBlurInElementId = `char:${number}`;

export interface SoftBlurInTimingProps {
  text: string;
}

const STAGGER = 1;
/** Frames a letter takes to come in. */
const LENGTH = 27;
const TRAVEL = 9;

export const softBlurInTimeline = defineTimeline<
  SoftBlurInElementId,
  SoftBlurInTimingProps
>(({ text }) =>
  Array.from(text).map((item, i) => ({
    id: `char:${i}`,
    lane: "Letters",
    label: item,
    start: i * STAGGER,
    length: LENGTH,
    follows: i > 0 ? `char:${i - 1}` : undefined,
    beats: { travel: TRAVEL },
  })),
);
