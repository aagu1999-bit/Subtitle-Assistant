/* The caption styles, by id.
 *
 * Lives in src/looks, not src/vendor: everything under vendor/ is remocn's
 * code verbatim, and a test enforces that by requiring the MIT notice on
 * every file there. This file is ours, so it belongs on this side of the
 * line.
 *
 * Not vendored code -- this file is ours. It exists so that nothing
 * downstream has to import thirty-one modules by hand, and so adding a
 * style is one line here rather than an edit in Root.tsx, the wrapper and
 * the recipe list.
 *
 * Every one of these takes remocn's `CaptionBaseProps`: a `captions` array
 * in @remotion/captions' shape, plus fontSize, fontWeight and colour. The
 * handful with extras (keywords, emoji, speakerColors) accept them as
 * optional props, so one call site can drive all of them.
 */
import type { CaptionBaseProps } from "../vendor/remocn/lib/caption-core";
import { CaptionActivePop } from "../vendor/remocn/captions/caption-active-pop";
import { CaptionBlurIn } from "../vendor/remocn/captions/caption-blur-in";
import { CaptionBounceIn } from "../vendor/remocn/captions/caption-bounce-in";
import { CaptionCube } from "../vendor/remocn/captions/caption-cube";
import { CaptionDimProgress } from "../vendor/remocn/captions/caption-dim-progress";
import { CaptionDrop } from "../vendor/remocn/captions/caption-drop";
import { CaptionEmoji } from "../vendor/remocn/captions/caption-emoji";
import { CaptionHandwrite } from "../vendor/remocn/captions/caption-handwrite";
import { CaptionHighlightBox } from "../vendor/remocn/captions/caption-highlight-box";
import { CaptionKaraoke } from "../vendor/remocn/captions/caption-karaoke";
import { CaptionKnockout } from "../vendor/remocn/captions/caption-knockout";
import { CaptionLabelMaker } from "../vendor/remocn/captions/caption-label-maker";
import { CaptionMarker } from "../vendor/remocn/captions/caption-marker";
import { CaptionOutline } from "../vendor/remocn/captions/caption-outline";
import { CaptionProsody } from "../vendor/remocn/captions/caption-prosody";
import { CaptionRedact } from "../vendor/remocn/captions/caption-redact";
import { CaptionRise } from "../vendor/remocn/captions/caption-rise";
import { CaptionScramble } from "../vendor/remocn/captions/caption-scramble";
import { CaptionSlice } from "../vendor/remocn/captions/caption-slice";
import { CaptionSlot } from "../vendor/remocn/captions/caption-slot";
import { CaptionSpeaker } from "../vendor/remocn/captions/caption-speaker";
import { CaptionSplitFlap } from "../vendor/remocn/captions/caption-split-flap";
import { CaptionStack } from "../vendor/remocn/captions/caption-stack";
import { CaptionStamp } from "../vendor/remocn/captions/caption-stamp";
import { CaptionSubtitle } from "../vendor/remocn/captions/caption-subtitle";
import { CaptionTeleprompter } from "../vendor/remocn/captions/caption-teleprompter";
import { CaptionTimeline } from "../vendor/remocn/captions/caption-timeline";
import { CaptionTypewriter } from "../vendor/remocn/captions/caption-typewriter";
import { CaptionUnderline } from "../vendor/remocn/captions/caption-underline";
import { CaptionWeight } from "../vendor/remocn/captions/caption-weight";
import { CaptionWordPop } from "../vendor/remocn/captions/caption-word-pop";

/** Anything a style may additionally accept. All optional, all ignored by
 *  the styles that do not use them. */
export type CaptionExtraProps = {
  /** The colour of the word being spoken. Most styles take it. */
  activeColor?: string;
  /** Words to emphasise -- marker, stamp and stack use it. */
  keywords?: string[];
  /** A word -> emoji map, not a single emoji. Only caption-emoji reads it. */
  emoji?: Record<string, string>;
  /** Speaker label -> colour. Only caption-speaker reads it. */
  speakerColors?: Record<string, string>;
};

export type CaptionStyleComponent = React.FC<CaptionBaseProps & CaptionExtraProps>;

/* Typed as a Record of the common component type, NOT `as const`. Indexing
 * an `as const` map yields a union of all thirty-one component types, and
 * assigning props to that union means satisfying every one of them at once
 * -- so a `keywords` meant for the marker style was checked against the
 * emoji style's `Record<string, string>` and the build failed. */
export const CAPTION_STYLES: Record<string, CaptionStyleComponent> = {
  "active-pop": CaptionActivePop,
  "blur-in": CaptionBlurIn,
  "bounce-in": CaptionBounceIn,
  "cube": CaptionCube,
  "dim-progress": CaptionDimProgress,
  "drop": CaptionDrop,
  "emoji": CaptionEmoji,
  "handwrite": CaptionHandwrite,
  "highlight-box": CaptionHighlightBox,
  "karaoke": CaptionKaraoke,
  "knockout": CaptionKnockout,
  "label-maker": CaptionLabelMaker,
  "marker": CaptionMarker,
  "outline": CaptionOutline,
  "prosody": CaptionProsody,
  "redact": CaptionRedact,
  "rise": CaptionRise,
  "scramble": CaptionScramble,
  "slice": CaptionSlice,
  "slot": CaptionSlot,
  "speaker": CaptionSpeaker,
  "split-flap": CaptionSplitFlap,
  "stack": CaptionStack,
  "stamp": CaptionStamp,
  "subtitle": CaptionSubtitle,
  "teleprompter": CaptionTeleprompter,
  "timeline": CaptionTimeline,
  "typewriter": CaptionTypewriter,
  "underline": CaptionUnderline,
  "weight": CaptionWeight,
  "word-pop": CaptionWordPop,
};

export type CaptionStyleId = string;

/** Plain broadcast subtitles. What an unknown id falls back to: a readable
 *  caption beats a blank frame. */
export const DEFAULT_CAPTION_STYLE: CaptionStyleId = "subtitle";

export const captionStyleIds = (): CaptionStyleId[] =>
  Object.keys(CAPTION_STYLES);
