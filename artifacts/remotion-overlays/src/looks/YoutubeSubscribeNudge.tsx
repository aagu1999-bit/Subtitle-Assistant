import { type Tokens } from "../tokens";
import { YouTubeSubscribeNudge } from "./youtube-subscribe-nudge.element";
import React from "react";
import { staticFile, useVideoConfig } from "remotion";
import { LookFrame } from "./LookFrame";

export const YoutubeSubscribeNudgeLook: React.FC<
  Partial<Tokens> & { channelName?: string; channelHandle?: string; avatarSrc?: string }
> = ({ channelName, channelHandle, avatarSrc, ...tokens }) => {
  const { durationInFrames } = useVideoConfig();
  return (
    <LookFrame tokens={tokens} align="lower" scale={0.92}>
      <YouTubeSubscribeNudge
        clickSrc={staticFile("elements/youtube-subscribe-nudge/mouse-click.wav")}
        dingSrc={staticFile("elements/youtube-subscribe-nudge/ding.wav")}
        durationInFrames={durationInFrames}
        name="YouTube Subscribe Nudge"
        from={0}
        channelName={channelName}
        channelHandle={channelHandle}
        // Was staticFile(".../remotion-logo.png"), so a subscribe nudge in
        // anyone's video advertised Remotion's channel. The user's own mark
        // if they have one, a plain disc if not -- never someone else's.
        avatarSrc={avatarSrc}
        style={{ width: 760, height: 240, position: "relative" }}
      />
    </LookFrame>
  );
};
