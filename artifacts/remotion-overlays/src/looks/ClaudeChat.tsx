import React from "react";
import { AbsoluteFill } from "remotion";
import { withTokens, type Tokens } from "../tokens";
import { ClaudeChat } from "../vendor/remotionui/scenes/claude-chat";

/**
 * RemotionUI's composer card: a prompt types itself and the send button
 * morphs out of a waveform.
 *
 * A CUTAWAY, not an overlay, and the difference is deliberate. Its root is
 * an AbsoluteFill painting the theme's page colour, with no prop to turn
 * that off, and its 980x560 reference stage is scaled against the
 * composition rather than its parent -- so clipping it to the card either
 * means editing a vendored file or leaving a dark panel floating around
 * it. Used as written it fills the frame, which is what a cutaway is: the
 * video cuts to the card for a few seconds and back.
 *
 * The recipe says so, so nobody picks it expecting it to sit over their
 * face. SearchResults, the other RemotionUI scene here, takes a
 * `backgroundColor` prop and so is a real overlay.
 */
export const ClaudeChatLook: React.FC<
  Partial<Tokens> & {
    prompt?: string;
    placeholder?: string;
    modelName?: string;
    modelTier?: string;
    speed?: number;
  }
> = ({ prompt, placeholder, modelName, modelTier, speed, ...tokenProps }) => {
  const t = withTokens(tokenProps);
  return (
    <AbsoluteFill>
      <ClaudeChat
        prompt={prompt}
        placeholder={placeholder}
        modelName={modelName}
        modelTier={modelTier}
        speed={speed}
        accentColor={t.brandColor}
        theme="dark"
      />
    </AbsoluteFill>
  );
};
