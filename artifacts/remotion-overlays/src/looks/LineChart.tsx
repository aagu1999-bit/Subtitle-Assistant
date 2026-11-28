import { type Tokens } from "../tokens";
import { LineChart, type LinePoint } from "./line-chart.element";
import React from "react";
import { useVideoConfig } from "remotion";
import { LookFrame } from "./LookFrame";

/** `series` arrives from the recipe's `fields`; absent, the element's own
 *  default readings draw against the axis they were drawn against before. */
export const LineChartLook: React.FC<
  Partial<Tokens> & { series?: readonly LinePoint[]; unit?: string }
> = ({ series, unit, ...tokens }) => {
  const { durationInFrames } = useVideoConfig();
  return (
    <LookFrame tokens={tokens} scale={0.9}>
      <LineChart
        durationInFrames={durationInFrames}
        name="Line Chart"
        from={0}
        series={series}
        unit={unit}
        // Same collapse as the bar chart: no box, so a 1600x640 viewBox
        // chart was squeezed into a 295px column. The svg is viewBox-based
        // and scales to whatever it is given, so it only needed a width.
        style={{ width: 1180, height: 820, position: "relative" }}
      />
    </LookFrame>
  );
};
