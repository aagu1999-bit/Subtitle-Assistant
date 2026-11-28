import { type Tokens } from "../tokens";
import { NumberCounter } from "./number-counter.element";
import React from "react";
import { useVideoConfig } from "remotion";
import { LookFrame } from "./LookFrame";

/** `to` is the figure the counter lands on. Absent, it lands on the
 *  element's own default -- which is the only number it could ever reach
 *  before. */
export const NumberCounterLook: React.FC<
  Partial<Tokens> & { to?: number; prefix?: string; suffix?: string }
> = ({ to, prefix, suffix, ...tokens }) => {
  const { durationInFrames } = useVideoConfig();
  return (
    <LookFrame tokens={tokens}>
      <NumberCounter
        durationInFrames={durationInFrames}
        name="Number Counter"
        from={0}
        to={to}
        prefix={prefix}
        suffix={suffix}
        style={{ width: 640, height: 200, position: "relative" }}
      />
    </LookFrame>
  );
};
