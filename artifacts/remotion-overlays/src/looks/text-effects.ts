/* remocn's single-slot text animations, by id.
 *
 * Ours, not vendored -- everything under vendor/ is remocn verbatim and a
 * test enforces that with the MIT notice.
 *
 * These are the cheap tier of remocn's catalogue. Of 467 components that
 * need no new dependency, 416 have a distinct content signature and 408
 * are one-offs: a `{connector, entries, finale, roll}` scene cannot share a
 * wrapper with anything. These take exactly one prop, `text`, so one
 * wrapper drives all of them and adding another is one line here.
 *
 * Fourteen qualified on props; twelve are here. `staggered-fade-up` and
 * `ruler-align` were dropped after rendering them: both paint a full-frame
 * opaque background -- measured at 100% opaque against 0.4-0.7% for every
 * other one in this list -- so as an overlay they would hide the video
 * completely. They are standalone scenes, not overlays, and no prop turns
 * one into the other.
 */
import type { CSSProperties } from "react";
import { BlurOutUp } from "../vendor/remocn/text/blur-out-up";
import { BottomUpLetters } from "../vendor/remocn/text/bottom-up-letters";
import { FocusBlurResolve } from "../vendor/remocn/text/focus-blur-resolve";
import { KineticCenterBuild } from "../vendor/remocn/text/kinetic-center-build";
import { LineByLineSlide } from "../vendor/remocn/text/line-by-line-slide";
import { MaskRevealUp } from "../vendor/remocn/text/mask-reveal-up";
import { PerCharacterRise } from "../vendor/remocn/text/per-character-rise";
import { ScaleDownFade } from "../vendor/remocn/text/scale-down-fade";
import { ShortSlideDown } from "../vendor/remocn/text/short-slide-down";
import { ShortSlideRight } from "../vendor/remocn/text/short-slide-right";
import { SoftBlurIn } from "../vendor/remocn/text/soft-blur-in";
import { TopDownLetters } from "../vendor/remocn/text/top-down-letters";

export type TextEffectProps = {
  readonly text: string;
  readonly fontSize?: number;
  readonly color?: string;
  readonly fontWeight?: number;
  readonly speed?: number;
  readonly className?: string;
  readonly style?: CSSProperties;
};

export type TextEffectComponent = React.FC<TextEffectProps>;

export const TEXT_EFFECTS: Record<string, TextEffectComponent> = {
  "blur-out-up": BlurOutUp,
  "bottom-up-letters": BottomUpLetters,
  "focus-blur-resolve": FocusBlurResolve,
  "kinetic-center-build": KineticCenterBuild,
  "line-by-line-slide": LineByLineSlide,
  "mask-reveal-up": MaskRevealUp,
  "per-character-rise": PerCharacterRise,
  "scale-down-fade": ScaleDownFade,
  "short-slide-down": ShortSlideDown,
  "short-slide-right": ShortSlideRight,
  "soft-blur-in": SoftBlurIn,
  "top-down-letters": TopDownLetters,
};

export const DEFAULT_TEXT_EFFECT = "soft-blur-in";

/* What each effect actually DRAWS with, so the fitter can measure the same
 * thing. fitText sees only what it is told: it cannot read the component's
 * CSS, and getting this wrong is not a small error -- NameLowerThird
 * overflowed its plate by exactly one pixel per character until its
 * letterSpacing was handed over.
 *
 * All twelve share one family. The tracking is per effect, and these are
 * NEGATIVE, so measuring without them under-sizes rather than overflows --
 * but at 96px, -0.05em is nearly 5px a character, which over a long title
 * is a whole word's worth of width thrown away.
 *
 * A test parses the vendored files and fails if either of these drifts
 * from what is really in them. Keep that test, or this silently rots the
 * next time remocn is re-downloaded.
 */
export const TEXT_EFFECT_FONT_FAMILY =
  "var(--font-geist-sans), -apple-system, BlinkMacSystemFont, sans-serif";

export const TEXT_EFFECT_TRACKING: Record<string, string> = {
  "blur-out-up": "-0.03em",
  "bottom-up-letters": "-0.05em",
  "focus-blur-resolve": "-0.03em",
  "kinetic-center-build": "-0.03em",
  "line-by-line-slide": "-0.03em",
  "mask-reveal-up": "-0.03em",
  "per-character-rise": "-0.05em",
  "scale-down-fade": "-0.03em",
  "short-slide-down": "-0.03em",
  "short-slide-right": "-0.03em",
  "soft-blur-in": "-0.05em",
  "top-down-letters": "-0.05em",
};

/* These two set `whiteSpace: "nowrap"`, so their text CANNOT wrap and the
 * whole string has to fit on one line. The other ten wrap, and forcing
 * their string onto one line would shrink it for no reason. Measured: on
 * the long phrase, short-slide-down was the one effect of twelve already
 * inside the frame, because it is short by design. */
export const TEXT_EFFECT_NOWRAP = new Set<string>([
  "kinetic-center-build",
  "short-slide-down",
]);

export const textEffectIds = (): string[] => Object.keys(TEXT_EFFECTS);
