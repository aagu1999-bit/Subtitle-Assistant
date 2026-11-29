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

// The text settling in, then scaling down and fading out at the end of the
// clip. Frames on the 30 fps scene timeline, after `speed`. The ids are
// public: a saved `timing` prop refers to them.

export type ScaleDownFadeElementId = "enter" | "exit";

export interface ScaleDownFadeTimingProps {
  text: string;
}

const ENTER = 16;
const EXIT = 11;

// The exit ends on the last frame of the scene, never before the enter ends.
export const scaleDownFadeTimeline = defineTimeline<
  ScaleDownFadeElementId,
  ScaleDownFadeTimingProps
>(({ text }, { length }) => {
  const exitStart = Math.max(ENTER, length - EXIT);
  return [
    { id: "enter", lane: "Text", label: text, start: 0, length: ENTER },
    {
      id: "exit",
      lane: "Text",
      label: text,
      start: exitStart,
      length: length - exitStart,
    },
  ];
});
