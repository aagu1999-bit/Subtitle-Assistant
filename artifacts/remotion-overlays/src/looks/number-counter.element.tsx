import { TOKENS } from "../tokens";
import {loadFont} from '@remotion/google-fonts/Inter';
import {SAFE_X, useFittedFontSize, useFontReady} from './fit';
import React from 'react';
import {
	Easing,
	Interactive,
	interpolate,
	useCurrentFrame,
	useVideoConfig,
	type InteractiveTransformProps,
} from 'remotion';

const {fontFamily, waitUntilDone} = loadFont('normal', {
	subsets: ['latin'],
	weights: ['800'],
});

/** `to` goes up to 999,999,999, which at the designed 150px is eleven
 *  glyphs of tabular Inter plus whatever prefix and suffix were given.
 *  Measured at the fixed size: the ink reached x=15..1068, so both ends
 *  were outside the safe band and the comma groups were being cut. */
const MAX_W = 1080 - SAFE_X * 2;
const MAX_FONT_SIZE = 150;

/**
 * What it counted to before anyone could say otherwise.
 *
 * `24813` was written into the component, so every counter this app has
 * rendered reached the same number -- in videos where it reads as a figure
 * the user is claiming. A look that shows a number must take it as content.
 */
const DEFAULT_TO = 24813;

// brandColor is optional so Studio previews unchanged; at render time
// _remotion_look_props supplies the project's own, resolved from tokens.py.
const NumberCounterInner: React.FC<
	InteractiveTransformProps & {
		readonly brandColor?: string;
		readonly to?: number;
		readonly prefix?: string;
		readonly suffix?: string;
	}
> = ({style, brandColor, to, prefix, suffix}) => {
	const frame = useCurrentFrame();
	const {durationInFrames} = useVideoConfig();

	const progress = interpolate(frame, [0, durationInFrames * 0.75], [0, 1], {
		extrapolateLeft: 'clamp',
		extrapolateRight: 'clamp',
		easing: Easing.out(Easing.exp),
	});

	const target = Number.isFinite(to as number) ? (to as number) : DEFAULT_TO;
	const current = Math.round(progress * target);

	const affix = (t?: string) => t ?? '';
	const drawn = affix(prefix) + current.toLocaleString('en-US') + affix(suffix);
	// Measured against the FINAL string, not the current one. Fitting what
	// is on screen this frame would resize the counter as digits are added,
	// so it would appear to shrink while it counted up.
	const widest =
		affix(prefix) + target.toLocaleString('en-US') + affix(suffix);
	const fontReady = useFontReady(waitUntilDone);
	const fontSize = useFittedFontSize({
		text: widest,
		withinWidth: MAX_W,
		maxFontSize: MAX_FONT_SIZE,
		fontFamily,
		fontWeight: 800,
		letterSpacing: '-0.03em',
		fontReady,
	});

	return (
		<Interactive.Div
			name="Container"
			showInTimeline={false}
			style={{
				display: 'flex',
				width: '100%',
				height: '100%',
				alignItems: 'center',
				justifyContent: 'center',
				fontFamily,
				fontSize,
				fontWeight: 800,
				color: `var(--brand, ${TOKENS.brandColor})`,
				fontVariantNumeric: 'tabular-nums',
				letterSpacing: '-0.03em',
				lineHeight: 1,
				...style,
			}}
		>
			{drawn}
		</Interactive.Div>
	);
};

export const NumberCounter = Interactive.create({
	Component: NumberCounterInner,
	componentName: '<NumberCounter>',
});