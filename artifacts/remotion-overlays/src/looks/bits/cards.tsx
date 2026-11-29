import React from "react";
import { Easing, Img, interpolate } from "remotion";
import { BitsStage, CYAN, FONT, GOLD, MINT, useClock, type BitsCardProps, type BitsCountProps } from "./shared";
import { FitText } from "../fit";

/* Every card here is a FIXED width with 28px of padding, and every slot in
 * it used to draw user text at a FIXED font size. So the first name longer
 * than "ALEX CHEN" ran straight out of the card -- measured: ProfileCard
 * given a 40-character name drew to x=1080, the frame's own edge, while
 * the card it belongs to ends at 750.
 *
 * `inner()` is the only width that matters: the card's, less its padding.
 * Pass it to FitText and the slot shrinks instead of spilling. */
const CARD_PAD = 28;
const inner = (cardWidth: number) => cardWidth - CARD_PAD * 2;
const CARD_W = 420;          // the default Card width
const SWAP_W = 340;
const STACK_W = 360;
const CAROUSEL_W = 200;
const BOUNCE_W = 210;

const Card: React.FC<{
  width?: number; height?: number; children: React.ReactNode;
  style?: React.CSSProperties; glow?: string;
}> = ({ width = 420, height = 520, children, style, glow = GOLD }) => (
  <div style={{
    width, height, borderRadius: 28, padding: 28, boxSizing: "border-box",
    background: "linear-gradient(180deg, rgba(255,255,255,0.14), rgba(255,255,255,0.04))",
    border: "1px solid rgba(255,255,255,0.22)",
    boxShadow: `0 24px 80px rgba(0,0,0,0.35), 0 0 40px ${glow}22`,
    color: "#fff", fontFamily: "Inter, system-ui, sans-serif",
    display: "flex", flexDirection: "column", ...style,
  }}>{children}</div>
);

// Nothing here is invented any more. The avatar, the handle and the numbers
// are drawn only when they were given; the follower counts used to be the
// literals "124k views" and "8.2k likes", rendered as if they were this
// person's real figures in a video they publish.
export const ProfileCardLook: React.FC<BitsCardProps> = ({
  text = "ALEX CHEN", name, handle, views, likes, avatar,
}) => {
  const who = name || text;
  const stats: Array<[string, string]> = [];
  if (views) stats.push([views, "views"]);
  if (likes) stats.push([likes, "likes"]);
  const { frame, fps } = useClock();
  const p = interpolate(frame, [0, fps * 0.5], [0, 1], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic),
  });
  return (
    <BitsStage>
      <div style={{ transform: `translateY(${(1 - p) * 40}px) scale(${0.92 + p * 0.08})`, opacity: p }}>
        <Card>
          <div style={{
            width: 120, height: 120, borderRadius: 60, margin: "12px auto 20px",
            background: `conic-gradient(from ${frame * 4}deg, ${GOLD}, ${MINT}, ${CYAN}, ${GOLD})`,
            padding: 4,
          }}>
            {avatar ? (
              <Img
                src={avatar}
                style={{ width: "100%", height: "100%", borderRadius: 56, objectFit: "cover" }}
              />
            ) : (
              <div style={{
                width: "100%", height: "100%", borderRadius: 56, background: "#111",
                display: "flex", alignItems: "center", justifyContent: "center",
                fontSize: 44, fontWeight: 800, color: GOLD,
              }}>{who.slice(0, 1)}</div>
            )}
          </div>
          <FitText
            withinWidth={inner(CARD_W)} maxFontSize={36} maxLines={2}
            fontFamily={FONT} fontWeight={800}
            style={{ textAlign: "center" }}
          >
            {who}
          </FitText>
          {handle ? (
            <FitText
              withinWidth={inner(CARD_W)} maxFontSize={20} maxLines={1}
              fontFamily={FONT}
              style={{ textAlign: "center", opacity: 0.7, marginTop: 6 }}
            >
              {handle.startsWith("@") ? handle : "@" + handle}
            </FitText>
          ) : null}
          {stats.length ? (
            <div style={{ display: "flex", justifyContent: "space-around", marginTop: "auto", paddingTop: 20 }}>
              {stats.map(([n, l]) => (
                <div key={l} style={{ textAlign: "center" }}>
                  <FitText
                    withinWidth={Math.floor(inner(CARD_W) / 2) - 12}
                    maxFontSize={28} maxLines={1}
                    fontFamily={FONT} fontWeight={800}
                    style={{ color: GOLD }}
                  >
                    {n}
                  </FitText>
                  <div style={{ opacity: 0.6, fontSize: 16 }}>{l}</div>
                </div>
              ))}
            </div>
          ) : null}
        </Card>
      </div>
    </BitsStage>
  );
};

export const SpotlightCardLook: React.FC<BitsCardProps> = ({ text = "SPOTLIGHT" }) => {
  const { frame, durationInFrames } = useClock();
  const x = interpolate(frame, [0, durationInFrames], [10, 90]);
  const y = 30 + Math.sin(frame / 18) * 18;
  return (
    <BitsStage>
      <Card style={{
        background: `radial-gradient(420px 280px at ${x}% ${y}%, ${GOLD}55, rgba(20,20,28,0.92) 55%)`,
        justifyContent: "flex-end",
      }}>
        <FitText
          withinWidth={inner(CARD_W)} maxFontSize={40} maxLines={3}
          fontFamily={FONT} fontWeight={800}
        >
          {text}
        </FitText>
        <div style={{ opacity: 0.7, marginTop: 8 }}>A light that travels on the clock.</div>
      </Card>
    </BitsStage>
  );
};

export const GlassSurfaceLook: React.FC<BitsCardProps> = ({ text = "GLASS" }) => (
  <BitsStage>
    <Card style={{
      background: "linear-gradient(135deg, rgba(255,255,255,0.22), rgba(255,255,255,0.05))",
      border: "1px solid rgba(255,255,255,0.4)",
      justifyContent: "center", alignItems: "center",
    }}>
      <FitText
        withinWidth={inner(CARD_W)} maxFontSize={48} maxLines={3}
        fontFamily={FONT} fontWeight={800}
        style={{ color: GOLD, textAlign: "center" }}
      >
        {text}
      </FitText>
    </Card>
  </BitsStage>
);

export const TiltedCardLook: React.FC<BitsCardProps> = ({ text = "TILT" }) => {
  const { frame } = useClock();
  const rx = Math.sin(frame / 16) * 12;
  const ry = Math.cos(frame / 20) * 16;
  return (
    <BitsStage>
      <div style={{ perspective: 900 }}>
        <Card style={{
          transform: `rotateX(${rx}deg) rotateY(${ry}deg)`,
          justifyContent: "center", alignItems: "center",
        }}>
          <FitText
            withinWidth={inner(CARD_W)} maxFontSize={48} maxLines={3}
            fontFamily={FONT} fontWeight={800}
            style={{ color: GOLD, textAlign: "center" }}
          >
            {text}
          </FitText>
        </Card>
      </div>
    </BitsStage>
  );
};

export const CardSwapLook: React.FC<BitsCardProps> = ({ labels = ["One", "Two"] }) => {
  const { frame, durationInFrames } = useClock();
  const a = labels[0] || "One";
  const b = labels[1] || "Two";
  const t = interpolate(frame, [durationInFrames * 0.2, durationInFrames * 0.7], [0, 1], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.inOut(Easing.cubic),
  });
  const card = (label: string, front: boolean) => (
    <Card width={SWAP_W} height={420} style={{
      position: "absolute",
      transform: front
        ? `translate(${(0.5 - t) * 220}px, 0) scale(${1 - t * 0.08})`
        : `translate(${(t - 0.5) * 220}px, 0) scale(${0.92 + t * 0.08})`,
      zIndex: front ? (t < 0.5 ? 2 : 1) : (t < 0.5 ? 1 : 2),
      justifyContent: "center", alignItems: "center",
    }}>
      <FitText
        withinWidth={inner(SWAP_W)} maxFontSize={44} maxLines={2}
        fontFamily={FONT} fontWeight={800}
        style={{ color: GOLD, textAlign: "center" }}
      >
        {label}
      </FitText>
    </Card>
  );
  return (
    <BitsStage>
      <div style={{ position: "relative", width: 420, height: 420 }}>
        {card(a, true)}
        {card(b, false)}
      </div>
    </BitsStage>
  );
};

export const CardStackLook: React.FC<BitsCardProps> = ({ labels = ["One", "Two", "Three"] }) => {
  const { frame, fps } = useClock();
  const items = labels.slice(0, 4);
  return (
    <BitsStage>
      <div style={{ position: "relative", width: 380, height: 480 }}>
        {items.map((label, i) => {
          const p = interpolate(frame, [i * 4, i * 4 + fps * 0.4], [0, 1], {
            extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic),
          });
          const n = items.length;
          return (
            <Card key={i} width={STACK_W} height={440} style={{
              position: "absolute", left: 10 + i * 10, top: (n - 1 - i) * 18,
              transform: `translateY(${(1 - p) * 30}px) rotate(${(i - 1) * 3}deg)`,
              opacity: p, zIndex: i,
              justifyContent: "center", alignItems: "center",
            }}>
              <FitText
                withinWidth={inner(STACK_W)} maxFontSize={40} maxLines={2}
                fontFamily={FONT} fontWeight={800}
                style={{ color: GOLD, textAlign: "center" }}
              >
                {label}
              </FitText>
            </Card>
          );
        })}
      </div>
    </BitsStage>
  );
};

export const CircularCarouselLook: React.FC<BitsCardProps> = ({ labels = ["One", "Two", "Three"] }) => {
  const { frame } = useClock();
  const items = labels.slice(0, 5);
  const n = Math.max(1, items.length);
  return (
    <BitsStage>
      <div style={{ position: "relative", width: 720, height: 720 }}>
        {items.map((label, i) => {
          const ang = (i / n) * Math.PI * 2 + (frame / 40);
          const x = Math.cos(ang) * 240;
          const y = Math.sin(ang) * 150;
          const depth = (Math.sin(ang) + 1) / 2;
          return (
            <Card key={i} width={CAROUSEL_W} height={260} style={{
              position: "absolute", left: 260 + x, top: 230 + y,
              transform: `scale(${0.72 + depth * 0.32})`,
              zIndex: Math.round(depth * 10),
              opacity: 0.55 + depth * 0.45,
              justifyContent: "center", alignItems: "center",
            }}>
              <FitText
                withinWidth={inner(CAROUSEL_W)} maxFontSize={28} maxLines={3}
                fontFamily={FONT} fontWeight={800}
                style={{ color: GOLD, textAlign: "center" }}
              >
                {label}
              </FitText>
            </Card>
          );
        })}
      </div>
    </BitsStage>
  );
};

export const BounceCardsLook: React.FC<BitsCardProps> = ({ labels = ["One", "Two", "Three"] }) => {
  const { frame, fps } = useClock();
  const items = labels.slice(0, 3);
  return (
    <BitsStage>
      <div style={{ display: "flex", gap: 18, alignItems: "flex-end" }}>
        {items.map((label, i) => {
          const t0 = 6 + i * 6;
          const y = interpolate(frame, [t0, t0 + fps * 0.45], [220, 0], {
            extrapolateLeft: "clamp", extrapolateRight: "clamp",
            easing: Easing.out(Easing.exp),
          });
          return (
            <Card key={i} width={BOUNCE_W} height={280} style={{
              transform: `translateY(${y}px)`,
              justifyContent: "center", alignItems: "center",
            }}>
              <FitText
                withinWidth={inner(BOUNCE_W)} maxFontSize={28} maxLines={3}
                fontFamily={FONT} fontWeight={800}
                style={{ color: GOLD, textAlign: "center" }}
              >
                {label}
              </FitText>
            </Card>
          );
        })}
      </div>
    </BitsStage>
  );
};

export const HoloCardLook: React.FC<BitsCardProps> = ({ text = "HOLO" }) => {
  const { frame } = useClock();
  return (
    <BitsStage>
      <Card style={{
        background: `linear-gradient(${frame * 3}deg, #ff9ad5, ${GOLD}, #7af0ff, #b794ff, #ff9ad5)`,
        justifyContent: "center", alignItems: "center",
      }}>
        <div style={{
          width: "100%", height: "100%", borderRadius: 20,
          background: "rgba(10,10,16,0.55)",
          display: "flex", alignItems: "center", justifyContent: "center",
          textShadow: `0 0 24px ${GOLD}`,
        }}>
          <FitText
            withinWidth={inner(CARD_W) - 24} maxFontSize={56} maxLines={3}
            fontFamily={FONT} fontWeight={800}
            style={{ color: "#fff", textAlign: "center" }}
          >
            {text}
          </FitText>
        </div>
      </Card>
    </BitsStage>
  );
};

export const BitsCounterLook: React.FC<BitsCountProps> = ({ to = 10000, color = GOLD }) => {
  const { frame, durationInFrames } = useClock();
  const n = interpolate(frame, [0, durationInFrames * 0.75], [0, to], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic),
  });
  return (
    <BitsStage>
      <Card height={360} style={{ justifyContent: "center", alignItems: "center" }}>
        <div style={{ opacity: 0.6, letterSpacing: 3, fontSize: 16, marginBottom: 12 }}>COUNT</div>
        <FitText
          withinWidth={inner(CARD_W)} maxFontSize={88} maxLines={1}
          fontFamily={FONT} fontWeight={800}
          style={{ color, fontVariantNumeric: "tabular-nums" }}
        >
          {Math.round(n).toLocaleString("en-US")}
        </FitText>
      </Card>
    </BitsStage>
  );
};
