import { TOKENS } from "../tokens";
import {loadFont} from '@remotion/google-fonts/Inter';
import React from 'react';
import {
	Easing,
	Interactive,
	interpolate,
	useCurrentFrame,
	type InteractiveTransformProps,
} from 'remotion';

const {fontFamily} = loadFont('normal', {
	subsets: ['latin'],
	weights: ['700', '800'],
});

export type LinePoint = {readonly label: string; readonly value: number};

/**
 * The series the chart drew when nobody could say otherwise -- read straight
 * out of module scope, so every line chart this app rendered was Mar..Sep,
 * 24..74, in someone's published video.
 */
const DEFAULT_POINTS: readonly LinePoint[] = [
	{label: 'Mar', value: 24},
	{label: 'Apr', value: 32},
	{label: 'May', value: 29},
	{label: 'Jun', value: 45},
	{label: 'Jul', value: 51},
	{label: 'Aug', value: 63},
	{label: 'Sep', value: 74},
];

const CHART_WIDTH = 1600;
const CHART_HEIGHT = 640;
const CHART_SIDE_PADDING = 16;
// The axis the default series was drawn against. Kept exactly as it was, so
// a chart given no data renders identically to before.
const DEFAULT_AXIS = {min: 20, max: 80, ticks: [80, 60, 40, 20]} as const;

/**
 * An axis that actually contains the caller's numbers.
 *
 * Fixed 20..80 bounds silently clipped anything outside them: a series of
 * real revenue figures would have drawn off the top of the chart, or flat
 * along it, and still looked like a chart.
 */
const axisFor = (values: readonly number[]) => {
	const lo = Math.min(...values);
	const hi = Math.max(...values);
	if (!Number.isFinite(lo) || !Number.isFinite(hi)) return DEFAULT_AXIS;
	if (hi === lo) {
		const pad = Math.max(1, Math.abs(hi) * 0.1);
		return {min: lo - pad, max: hi + pad, ticks: [hi + pad, hi, lo - pad]};
	}
	const pad = (hi - lo) * 0.15;
	const min = lo - pad;
	const max = hi + pad;
	const ticks = [0, 1, 2, 3].map((i) =>
		Math.round(max - (i * (max - min)) / 3),
	);
	return {min, max, ticks};
};

const springEasing = Easing.spring({
	damping: 14.5,
	mass: 0.8,
	overshootClamping: false,
	stiffness: 100,
});

const LineChartInner: React.FC<
	InteractiveTransformProps & {
		readonly series?: readonly LinePoint[];
		readonly unit?: string;
	}
> = ({style, series, unit}) => {
	// Named `series`, not `points`: the body already has a local `points`
	// holding the screen coordinates it draws the path through.
	// Two readings is the minimum a line can be drawn between, and the x
	// spacing divides by (length - 1).
	const usable = series && series.length > 1 ? series : null;
	const data = usable ?? DEFAULT_POINTS;
	const {min: MIN_VALUE, max: MAX_VALUE, ticks: Y_AXIS_VALUES} =
		usable ? axisFor(usable.map((d) => d.value)) : DEFAULT_AXIS;
	// The badge on the last reading used to be `{value}K`, hardcoded. With
	// the default series that reads correctly -- 74 is 74K. With a caller's
	// own numbers it does not: 3300 became "3300K", three point three
	// million, a unit nobody asked for. So the default keeps its K and real
	// data gets no unit unless the caller names one.
	const unitSuffix = usable ? (unit ?? '') : (unit ?? 'K');
	const frame = useCurrentFrame();
	const latestValueProgress =
		frame >= 70
			? 1
			: interpolate(frame, [58, 70], [0, 1], {
					easing: springEasing,
					extrapolateLeft: 'clamp',
					extrapolateRight: 'clamp',
				});
	// Which edge of the value badge to pin to its point. Centred in the
	// middle of the plot, but anchored at the ends, where a centred badge
	// overflows by half its own width -- and its width is the user's number.
	const points = data.map(({label, value}, index) => ({
		label,
		value,
		x:
			CHART_SIDE_PADDING +
			(index / (data.length - 1)) * (CHART_WIDTH - CHART_SIDE_PADDING * 2),
		y: ((MAX_VALUE - value) / (MAX_VALUE - MIN_VALUE)) * CHART_HEIGHT,
	}));
	const linePath = points.reduce((path, {x, y}, index) => {
		if (index === 0) {
			return `M ${x} ${y}`;
		}

		return `${path} L ${x} ${y}`;
	}, '');
	const latestPoint = points[points.length - 1];
	const latestFrac = latestPoint.x / CHART_WIDTH;
	const badgeAnchor =
		latestFrac > 0.85 ? '-100%' : latestFrac < 0.15 ? '0%' : '-50%';

	return (
		<Interactive.Div
			name="Background"
			showInTimeline={false}
			style={{
				alignItems: 'center',
				backgroundColor: '#f5f6f7',
				boxSizing: 'border-box',
				display: 'flex',
				height: '100%',
				justifyContent: 'center',
				padding: 160,
				width: '100%',
				...style,
			}}
		>
			<Interactive.Div
				name="Chart"
				style={{
					color: '#FFFFFF',
					display: 'flex',
					flexDirection: 'column',
					fontFamily,
					fontVariantNumeric: 'tabular-nums',
					height: '100%',
					justifyContent: 'center',
					width: '100%',
				}}
			>
				<Interactive.Div
					name="Plot area"
					style={{
						height: CHART_HEIGHT,
						marginBottom: 64,
						position: 'relative',
					}}
				>
					<svg
						viewBox={`0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`}
						preserveAspectRatio="none"
						style={{
							height: '100%',
							overflow: 'visible',
							position: 'absolute',
							width: '100%',
						}}
					>
						<Interactive.G
							name="Grid lines"
							fill="none"
							stroke="#d1d5db"
							strokeWidth={2}
						>
							{Y_AXIS_VALUES.map((value) => {
								const y =
									((MAX_VALUE - value) / (MAX_VALUE - MIN_VALUE)) *
									CHART_HEIGHT;

								return (
									<line
										key={value}
										x1={CHART_SIDE_PADDING}
										x2={CHART_WIDTH - CHART_SIDE_PADDING}
										y1={y}
										y2={y}
									/>
								);
							})}
						</Interactive.G>
						<Interactive.Path
							name="Trend line"
							d={linePath}
							fill="none"
							pathLength={1}
							stroke={`var(--brand, ${TOKENS.brandColor})`}
							strokeDasharray="1 1"
							strokeDashoffset={interpolate(frame, [14, 58], [1, 0], {
								easing: Easing.bezier(0, 0, 0.58, 1),
								extrapolateLeft: 'clamp',
								extrapolateRight: 'clamp',
							})}
							strokeLinecap="round"
							strokeLinejoin="round"
							strokeWidth={12}
						/>
						<Interactive.G
							name="Data points"
							fill="#ffffff"
							stroke={`var(--brand, ${TOKENS.brandColor})`}
							strokeWidth={8}
						>
							{points.map(({label, x, y}, index) => (
								<circle
									key={label}
									cx={x}
									cy={y}
									r={interpolate(
										frame,
										[
											index === 0 ? 7 : 14 + index * 7,
											index === 0 ? 15 : 22 + index * 7,
										],
										[0, 11],
										{
											easing: Easing.bezier(0.34, 1.56, 0.64, 1),
											extrapolateLeft: 'clamp',
											extrapolateRight: 'clamp',
										},
									)}
								/>
							))}
						</Interactive.G>
					</svg>
					<div
						style={{
							color: '#94A3B8',
							fontSize: 40,
							fontWeight: 700,
							height: 48,
							left: 0,
							position: 'absolute',
							right: 0,
							top: 'calc(100% + 64px)',
						}}
					>
						{data.map(({label}, index) =>
							index % 2 === 0 ? (
								<div
									key={label}
									style={{
										left: `${((CHART_SIDE_PADDING + (index / (data.length - 1)) * (CHART_WIDTH - CHART_SIDE_PADDING * 2)) / CHART_WIDTH) * 100}%`,
										position: 'absolute',
										top: 0,
										transform: 'translateX(-50%)',
									}}
								>
									<Interactive.Div
										name="X-axis label"
										style={{translate: '0px 0px'}}
									>
										{label}
									</Interactive.Div>
								</div>
							) : null,
						)}
					</div>
					{/* The badge was centred on its point (`translate: -50%`) with
					    `whiteSpace: nowrap`, and the LAST point sits at 99% of the
					    plot. So half the badge hung past the right edge, and how
					    much depended on the number: "12" fitted, 999,999,999 drew
					    to x=1080, the frame's own edge, with the digits cut off.
					    Anchoring instead of centring keeps it inside without
					    shrinking the figure, which is the whole point of the look. */}
					<div
						style={{
							left: `${(latestPoint.x / CHART_WIDTH) * 100}%`,
							position: 'absolute',
							top: `${(latestPoint.y / CHART_HEIGHT) * 100}%`,
							translate: `${badgeAnchor} -140%`,
						}}
					>
						<Interactive.Div
							name="Latest value"
							style={{
								backgroundColor: `var(--brand, ${TOKENS.brandColor})`,
								borderRadius: 12,
								color: '#ffffff',
								fontSize: 44,
								fontWeight: 800,
								lineHeight: 1,
								padding: '18px 24px',
								scale: `${latestValueProgress}`,
								transformOrigin: 'bottom center',
								visibility: frame <= 58 ? 'hidden' : 'visible',
								whiteSpace: 'nowrap',
								willChange: 'transform',
							}}
						>
							{latestPoint.value}
							{unitSuffix}
						</Interactive.Div>
					</div>
				</Interactive.Div>
			</Interactive.Div>
		</Interactive.Div>
	);
};

export const LineChart = Interactive.create({
	Component: LineChartInner,
	componentName: '<LineChart>',
});