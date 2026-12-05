import React from "react";
import { AbsoluteFill } from "remotion";
import { withTokens, type Tokens } from "../tokens";
import {
  SearchResultsPopulate,
  type SearchResult,
} from "../vendor/remotionui/scenes/search-results-populate";

/**
 * RemotionUI's search scene: a query types itself, results stream in and
 * then re-rank by score.
 *
 * `results` arrives from the recipe's `fields` as a list of rows, which the
 * `rows` field type added earlier this session already validates -- title,
 * detail and a 0-1 score, each clamped.
 *
 * A score is OPTIONAL, and most lists have none: the rows are usually
 * names somebody said, not ranked hits. Such a row draws no number (it
 * used to draw "NaN"), and with no scores at all there is no ranking, so
 * the "Best match" tag is not pinned to whichever row happens to be first
 * unless a tag was typed on purpose.
 */
export const SearchResultsLook: React.FC<
  Partial<Tokens> & {
    query?: string;
    results?: SearchResult[];
    placeholder?: string;
    countLabel?: string;
    topLabel?: string;
  }
> = ({ query, results, placeholder, countLabel, topLabel, ...tokenProps }) => {
  const t = withTokens(tokenProps);
  const ranked = (results ?? []).some(
    (r) => typeof r?.score === "number" && Number.isFinite(r.score),
  );
  // undefined lets the scene use its own default tag; "" draws none.
  const tag = topLabel ?? (results && !ranked ? "" : undefined);
  return (
    <AbsoluteFill
      style={{ background: "transparent", alignItems: "center",
               justifyContent: "center", padding: 60 }}
    >
      <SearchResultsPopulate
        query={query}
        results={results}
        placeholder={placeholder}
        countLabel={countLabel}
        topLabel={tag}
        accentColor={t.brandColor}
        theme="dark"
        // Its own prop, not an edit to the vendored file: the component
        // draws `backgroundColor ?? palette.page` full-frame, and left at
        // the default that is an opaque black sheet over the video.
        backgroundColor="transparent"
      />
    </AbsoluteFill>
  );
};
