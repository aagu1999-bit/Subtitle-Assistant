import React from "react";
import {
  AbsoluteFill,
  Img,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { withTokens, type Tokens } from "../tokens";

/**
 * One organic search result, lifted off the results page and held over the
 * footage. It reads as a cutaway to what someone found, not as a lower third.
 *
 * THE RULE: this component draws what it is handed and invents nothing.
 * Every prop is optional and an absent one draws NOTHING -- no placeholder
 * favicon, no default date, no sample snippet. With no title there is no
 * result, so the whole card stays off screen. serp_card.py is what decides
 * which props exist, and it only ever builds them from a search response.
 *
 * The colours and the typeface are the results page's own, on purpose, and
 * they do not follow the project's brand: a result recoloured to match a
 * channel is no longer an accurate picture of a result. The only token read
 * here is how long the exit takes.
 *
 * System fonts only. A web font would be fetched while rendering, which is a
 * fault this project has already removed more than once.
 */

export type SerpSnippetPart = { t: string; b?: boolean };

export type SerpCardProps = {
  source?: string;
  displayedLink?: string;
  favicon?: string;
  title?: string;
  date?: string;
  snippetParts?: SerpSnippetPart[];
};

// The results page's palette. Not tokens: nothing in the editor sets them.
const PAGE = "#ffffff";
const LINK = "#1a0dab";
const SITE = "#202124";
const META = "#4d5156";
const HAIRLINE = "#dadce0";
const FONT = "Arial, 'Liberation Sans', Roboto, 'Helvetica Neue', sans-serif";

const CLAMP = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

/** 0 to 1 as a row arrives, `delay` frames after the card. */
const useRise = (delay: number) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return spring({ frame: frame - delay, fps, config: { damping: 200, mass: 0.7 } });
};

const Row: React.FC<{ delay: number; children: React.ReactNode }> = ({ delay, children }) => {
  const p = useRise(delay);
  return (
    <div style={{ opacity: p, transform: `translateY(${(1 - p) * 18}px)` }}>{children}</div>
  );
};

const srcOf = (src: string) => (/^(https?:|data:|\/)/.test(src) ? src : staticFile(src));

export const SerpCardLook: React.FC<Partial<Tokens> & SerpCardProps> = ({
  source,
  displayedLink,
  favicon,
  title,
  date,
  snippetParts,
  ...tokenProps
}) => {
  const frame = useCurrentFrame();
  const { fps, width, durationInFrames } = useVideoConfig();
  const t = withTokens(tokenProps);

  // No title, no result. Nothing else on the card stands without one.
  if (!title) {
    return <AbsoluteFill style={{ background: "transparent" }} />;
  }

  // Sized against the frame, so the same card holds on 9:16, 1:1 and 16:9.
  const u = Math.min(width, 1080) / 1080;
  const cardW = Math.min(width * 0.88, 950 * u);

  const enter = spring({ frame, fps, config: { damping: 16, stiffness: 150, mass: 0.8 } });
  const exitFrames = Math.max(1, Math.round(t.fadeOutS * fps));
  const exit = interpolate(frame, [durationInFrames - exitFrames, durationInFrames], [0, 1], CLAMP);
  const opacity = Math.min(1, enter * 1.4) * (1 - exit);
  const scale = 0.94 + 0.06 * enter - 0.03 * exit;
  const lift = (1 - enter) * 44 * u;

  const parts = (snippetParts ?? []).filter((p) => p && typeof p.t === "string" && p.t);
  const hasHead = Boolean(source || displayedLink || favicon);

  return (
    <AbsoluteFill
      style={{ background: "transparent", alignItems: "center", justifyContent: "center" }}
    >
      <div
        style={{
          width: cardW,
          boxSizing: "border-box",
          padding: `${52 * u}px ${56 * u}px ${56 * u}px`,
          background: PAGE,
          borderRadius: 34 * u,
          boxShadow: `0 ${28 * u}px ${80 * u}px rgba(0,0,0,0.42), 0 ${4 * u}px ${14 * u}px rgba(0,0,0,0.22)`,
          fontFamily: FONT,
          opacity,
          transform: `translateY(${lift}px) scale(${scale})`,
        }}
      >
        {hasHead ? (
          <Row delay={3}>
            <div style={{ display: "flex", alignItems: "center", gap: 26 * u, marginBottom: 20 * u }}>
              {favicon ? (
                <div
                  style={{
                    width: 82 * u,
                    height: 82 * u,
                    flex: "none",
                    borderRadius: "50%",
                    background: "#f1f3f4",
                    border: `${2 * u}px solid ${HAIRLINE}`,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    overflow: "hidden",
                  }}
                >
                  <Img
                    src={srcOf(favicon)}
                    style={{ width: 52 * u, height: 52 * u, objectFit: "contain" }}
                  />
                </div>
              ) : null}
              <div style={{ minWidth: 0, flex: 1 }}>
                {source ? (
                  <div style={{ fontSize: 42 * u, lineHeight: 1.25, color: SITE }}>{source}</div>
                ) : null}
                {displayedLink ? (
                  <div
                    style={{
                      fontSize: 34 * u,
                      lineHeight: 1.3,
                      color: META,
                      whiteSpace: "nowrap",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                    }}
                  >
                    {displayedLink}
                  </div>
                ) : null}
              </div>
            </div>
          </Row>
        ) : null}

        <Row delay={7}>
          <div
            style={{
              fontSize: 60 * u,
              lineHeight: 1.24,
              color: LINK,
              // Three lines at most, then an ellipsis -- the way a long
              // title is shown on a narrow results page.
              display: "-webkit-box",
              WebkitLineClamp: 3,
              WebkitBoxOrient: "vertical",
              overflow: "hidden",
            }}
          >
            {title}
          </div>
        </Row>

        {parts.length || date ? (
          <Row delay={11}>
            <div
              style={{
                marginTop: 16 * u,
                fontSize: 41 * u,
                lineHeight: 1.5,
                color: META,
                display: "-webkit-box",
                WebkitLineClamp: 5,
                WebkitBoxOrient: "vertical",
                overflow: "hidden",
              }}
            >
              {date ? <span>{date}{parts.length ? " — " : ""}</span> : null}
              {parts.map((p, i) =>
                p.b ? (
                  <span key={i} style={{ fontWeight: 700, color: SITE }}>{p.t}</span>
                ) : (
                  <span key={i}>{p.t}</span>
                ),
              )}
            </div>
          </Row>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
