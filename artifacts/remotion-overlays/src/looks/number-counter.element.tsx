import { TOKENS } from "../tokens";
import {loadFont} from '@remotion/google-fonts/Inter';
import React from 'react';
import {
	Easing,
	Interactive,
	interpolate,
	useCurrentFrame,
	useVideoConfig,
	type InteractiveTransformProps,
} from 'remotion';

loadFont('normal', {
	subsets: ['latin'],
	weights: ['800'],
});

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
				fontFamily: 'Inter',
				fontSize: 150,
				fontWeight: 800,
				color: `var(--brand, ${TOKENS.brandColor})`,
				fontVariantNumeric: 'tabular-nums',
				letterSpacing: '-0.03em',
				lineHeight: 1,
				...style,
			}}
		>
			{(prefix ?? '') + current.toLocaleString('en-US') + (suffix ?? '')}
		</Interactive.Div>
	);
};

export const NumberCounter = Interactive.create({
	Component: NumberCounterInner,
	componentName: '<NumberCounter>',
});