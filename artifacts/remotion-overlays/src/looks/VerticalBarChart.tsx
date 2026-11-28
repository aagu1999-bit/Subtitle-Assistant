import { type Tokens } from "../tokens";
import { VerticalBarChart, type BarDatum } from "./vertical-bar-chart.element";
import React from "react";
import { useVideoConfig } from "remotion";
import { LookFrame } from "./LookFrame";

/** `bars` arrives from the recipe's `fields`; absent, the element's own
 *  default series draws, exactly as it did before. */
export const VerticalBarChartLook: React.FC<
  Partial<Tokens> & { bars?: readonly BarDatum[] }
> = ({ bars, ...tokens }) => {
  const { durationInFrames } = useVideoConfig();
  return (
    <LookFrame tokens={tokens} scale={0.88}>
      <VerticalBarChart
        durationInFrames={durationInFrames}
        name="Vertical Bar Chart"
        from={0}
        bars={bars}
        // An explicit box, because LookFrame centres its child in an
        // auto-sized div and this element's root is width/height: 100%.
        // Against an auto-sized parent that resolves to nothing, so the
        // bars -- sized as a percentage of it -- collapsed and the chart
        // rendered as a 168px sliver of labels. 1200 wide clears the
        // 1080 bar row plus the element's own 56px padding.
        style={{ width: 1200, height: 760, position: "relative" }}
      />
    </LookFrame>
  );
};
