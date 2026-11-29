import { TOKENS } from "../tokens";
import {loadFont} from '@remotion/google-fonts/Inter';
import {useFittedFontSize, useFontReady} from './fit';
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
	weights: ['500', '700'],
});

/** A real person's name belongs here, so there is no sensible default but
 *  the demo one it already had. */
/** The box the wrapper hands this element; LookFrame centres it. Fitting
 *  measures against this, because overflowing it is what ran off screen. */
const PLATE_W = 534;
/** Both bars. Also passed to the fitter -- see the note in the component. */
const LETTER_SPACING = '1px';
const BAR_PAD_X = 24;

const DEFAULT_NAME = 'Alex Morgan';
const DEFAULT_TITLE = 'Creative Developer';

const NameLowerThirdInner: React.FC<
	InteractiveTransformProps & {
		readonly personName?: string;
		readonly title?: string;
	}
> = ({style, personName, title}) => {
	// Both bars are whiteSpace:nowrap inside overflow:hidden, so a real job
	// title used to be cut mid-word at the frame edge -- measured: "Chief
	// Operating Officer and Head of Partnerships" reached x=1080 exactly.
	//
	// Fit to the PLATE, not the frame. The first attempt used the frame
	// less the safe band and still ran off: this element is given a fixed
	// 534px box which LookFrame centres, so its left edge sits at 273 and
	// anything wider than the plate overflows to the right regardless of
	// how much frame is left. 24px of the bar's own padding each side.
	//
	// LETTER_SPACING has to be handed to the fitter. Without it the title
	// overflowed by exactly 48px on a 48-character string and 38px on a
	// 38-character word -- one pixel per character, invisible to fitText,
	// which measures the text and not the CSS around it. The bars are
	// fit-content, so what ran off screen was the bar's own background.
	const fontReady = useFontReady(waitUntilDone);
	const boxWidth = PLATE_W - BAR_PAD_X * 2;
	const nameText = personName || DEFAULT_NAME;
	const titleText = title || DEFAULT_TITLE;
	const nameSize = useFittedFontSize({
		text: nameText, withinWidth: boxWidth, maxFontSize: 34,
		fontFamily, fontWeight: 700, fontReady,
		letterSpacing: LETTER_SPACING,
	});
	const titleSize = useFittedFontSize({
		text: titleText, withinWidth: boxWidth, maxFontSize: 34,
		fontFamily, fontWeight: 700, fontReady,
		letterSpacing: LETTER_SPACING,
	});
	const frame = useCurrentFrame();
	const {durationInFrames} = useVideoConfig();

	return (
		<Interactive.Div
			name="Container"
			showInTimeline={false}
			style={{
				display: 'flex',
				flexDirection: 'column',
				alignItems: 'flex-start',
				width: PLATE_W,
				height: 132,
				boxSizing: 'border-box',
				fontFamily,
				...style,
			}}
		>
			<Interactive.Div
				cropRight={interpolate(
					frame,
					[0, 20, durationInFrames - 24, durationInFrames - 4],
					[1, 0, 0, 1],
					{
						easing: [
							Easing.bezier(0.65, 0, 0.35, 1),
							Easing.linear,
							Easing.bezier(0.65, 0, 0.35, 1),
						],
						extrapolateLeft: 'clamp',
						extrapolateRight: 'clamp',
					},
				)}
				name="Name bar"
				style={{
					display: 'flex',
					alignItems: 'center',
					height: 66,
					boxSizing: 'border-box',
					padding: `0 ${BAR_PAD_X}px`,
					maxWidth: PLATE_W,
					overflow: 'hidden',
					backgroundColor: `var(--brand, ${TOKENS.brandColor})`,
					color: '#0F0F0F',
					fontSize: nameSize,
					fontWeight: 700,
					letterSpacing: LETTER_SPACING,
					lineHeight: 1,
					whiteSpace: 'nowrap',
				}}
			>
				{nameText}
			</Interactive.Div>
			<Interactive.Div
				cropRight={interpolate(
					frame,
					[4, 24, durationInFrames - 28, durationInFrames - 8],
					[1, 0, 0, 1],
					{
						easing: [
							Easing.bezier(0.65, 0, 0.35, 1),
							Easing.linear,
							Easing.bezier(0.65, 0, 0.35, 1),
						],
						extrapolateLeft: 'clamp',
						extrapolateRight: 'clamp',
					},
				)}
				name="Title bar"
				style={{
					display: 'flex',
					alignItems: 'center',
					height: 66,
					boxSizing: 'border-box',
					padding: `0 ${BAR_PAD_X}px`,
					maxWidth: PLATE_W,
					overflow: 'hidden',
					backgroundColor: '#18181b',
					color: '#ffffff',
					fontSize: titleSize,
					fontWeight: 700,
					letterSpacing: LETTER_SPACING,
					lineHeight: 1,
					whiteSpace: 'nowrap',
				}}
			>
				{titleText}
			</Interactive.Div>
		</Interactive.Div>
	);
};

export const NameLowerThird = Interactive.create({
	Component: NameLowerThirdInner,
	componentName: '<NameLowerThird>',
});