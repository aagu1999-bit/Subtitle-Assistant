import type { Caption } from "@remotion/captions";

/**
 * Spoken words -> the Caption[] the two caption Elements take.
 *
 * Both elements were already fully parameterised: `captions` is a required
 * prop on each. What was baked in was the wrapper, which handed them a
 * seven-token array reading "Captions can move with every spoken word." So
 * every caption look this app rendered, in every project, said that.
 *
 * The timings are spread evenly across the clip rather than taken from the
 * transcript. That is deliberate and worth stating plainly: a look is built
 * by _make_animation before _place_plan decides where on the timeline it
 * goes, so at the point these props are built there is no "what was said at
 * this moment" to read. Even spacing is honest about that -- the words are
 * the user's, the rhythm is not.
 */
export const captionsFromWords = (
  words: readonly string[],
  durationInFrames: number,
  fps: number,
): Caption[] => {
  const clean = words
    .map((w) => String(w ?? "").trim())
    .filter((w) => w.length > 0);
  if (clean.length === 0) return [];

  const totalMs = (durationInFrames / fps) * 1000;
  const perWord = totalMs / clean.length;

  return clean.map((word, i) => {
    const startMs = Math.round(i * perWord);
    const endMs = Math.round((i + 1) * perWord);
    return {
      // A leading space is how @remotion/captions joins tokens into a line;
      // without it every word runs into the last.
      text: i === 0 ? word : ` ${word}`,
      startMs,
      endMs,
      timestampMs: Math.round((startMs + endMs) / 2),
      confidence: null,
    };
  });
};
