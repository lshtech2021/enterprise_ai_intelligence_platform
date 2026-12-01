export type PreviewKind = "pdf" | "html" | "docx" | "other";

export const CITE_HIGHLIGHT_ID = "eaip-cite-hl";
export const CITE_HIGHLIGHT_CLASS = "eaip-cite-hl";

export function detectPreviewKind(
  mimeType: string,
  filename?: string | null,
): PreviewKind {
  const mime = (mimeType || "").toLowerCase();
  const name = (filename || "").toLowerCase();

  if (mime.includes("pdf") || name.endsWith(".pdf")) return "pdf";
  if (
    mime.includes("html") ||
    name.endsWith(".html") ||
    name.endsWith(".htm")
  ) {
    return "html";
  }
  if (
    mime.includes(
      "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ) ||
    mime.includes("application/msword") ||
    name.endsWith(".docx")
  ) {
    return "docx";
  }
  return "other";
}

/** Collapse whitespace for tolerant quote matching. */
export function normalizeQuoteText(value: string): string {
  return value.replace(/\s+/g, " ").trim();
}

export function findNormalizedQuoteIndex(
  haystack: string,
  quote: string | null | undefined,
): { start: number; end: number; needle: string } | null {
  const h = normalizeQuoteText(haystack).toLowerCase();
  let needle = normalizeQuoteText(quote || "").toLowerCase();
  if (needle.length < 8 || !h) return null;

  let start = h.indexOf(needle);
  if (start < 0 && needle.length > 48) {
    needle = needle.slice(0, 48);
    start = h.indexOf(needle);
  }
  if (start < 0 && needle.length > 24) {
    needle = needle.slice(0, 24);
    start = h.indexOf(needle);
  }
  if (start < 0) return null;
  return { start, end: start + needle.length, needle };
}

function wrapCiteMark(inner: string, first: boolean): string {
  const idAttr = first ? ` id="${CITE_HIGHLIGHT_ID}"` : "";
  return `<mark${idAttr} class="${CITE_HIGHLIGHT_CLASS}">${inner}</mark>`;
}

/**
 * Wrap the first quote match in HTML with an anchored highlight box.
 * Operates on plain-text-ish HTML by searching the raw string (best-effort).
 */
export function highlightHtml(html: string, quote?: string | null): string {
  const needle = normalizeQuoteText(quote || "");
  if (needle.length < 8) return html;

  // Prefer matching against tag-stripped text for location, then replace in raw HTML
  // with a simple first-occurrence replace of the original quote substring.
  const escaped = needle.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  try {
    let used = false;
    const replaced = html.replace(new RegExp(escaped, "i"), (match) => {
      if (used) return match;
      used = true;
      return wrapCiteMark(match, true);
    });
    if (used) return replaced;

    // Fallback: whitespace-tolerant search on stripped text → not reconstructable;
    // try progressive prefixes of the quote against raw HTML.
    for (const len of [needle.length, 48, 24].filter((n) => n >= 8)) {
      const part = needle.slice(0, len).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      let once = false;
      const next = html.replace(new RegExp(part, "i"), (match) => {
        if (once) return match;
        once = true;
        return wrapCiteMark(match, true);
      });
      if (once) return next;
    }
  } catch {
    return html;
  }
  return html;
}

export type PdfTextItemLike = { str: string };

export type PdfItemHighlight = {
  /** Absolute character offsets into this item's `str` to highlight (inclusive start, exclusive end). */
  ranges: Array<{ start: number; end: number; isFirst: boolean }>;
};

/**
 * Map a quote onto PDF.js text-layer items (which often split words across spans).
 * Builds a whitespace-normalized haystack while tracking item boundaries.
 */
export function findQuoteInPdfTextItems(
  items: PdfTextItemLike[],
  quote: string | null | undefined,
): { matched: boolean; byIndex: Map<number, PdfItemHighlight> } {
  const byIndex = new Map<number, PdfItemHighlight>();
  if (!items.length) return { matched: false, byIndex };

  // Build normalized haystack and map each normalized char back to (itemIndex, rawOffset).
  type MapEntry = { itemIndex: number; rawOffset: number };
  const normChars: string[] = [];
  const normMap: MapEntry[] = [];
  let lastWasSpace = true;

  items.forEach((item, itemIndex) => {
    const raw = item.str ?? "";
    for (let i = 0; i < raw.length; i++) {
      const ch = raw[i];
      if (/\s/.test(ch)) {
        if (!lastWasSpace && normChars.length > 0) {
          normChars.push(" ");
          normMap.push({ itemIndex, rawOffset: i });
          lastWasSpace = true;
        }
      } else {
        normChars.push(ch.toLowerCase());
        normMap.push({ itemIndex, rawOffset: i });
        lastWasSpace = false;
      }
    }
    // Treat item boundaries as soft spaces when next item starts with a letter.
  });

  // Trim trailing space
  while (normChars.length && normChars[normChars.length - 1] === " ") {
    normChars.pop();
    normMap.pop();
  }

  const haystack = normChars.join("");
  const found = findNormalizedQuoteIndex(haystack, quote);
  if (!found) return { matched: false, byIndex };

  // found.start/end are indexes into lowercase normalized haystack — same as normMap.
  for (let n = found.start; n < found.end && n < normMap.length; n++) {
    const { itemIndex, rawOffset } = normMap[n];
    const existing = byIndex.get(itemIndex) ?? { ranges: [] };
    const last = existing.ranges[existing.ranges.length - 1];
    if (last && last.end === rawOffset) {
      last.end = rawOffset + 1;
    } else {
      existing.ranges.push({
        start: rawOffset,
        end: rawOffset + 1,
        isFirst: false,
      });
    }
    byIndex.set(itemIndex, existing);
  }

  // Mark only the first highlighted range for scrollIntoView anchoring.
  outer: for (const hl of byIndex.values()) {
    for (const r of hl.ranges) {
      r.isFirst = true;
      break outer;
    }
  }

  return { matched: byIndex.size > 0, byIndex };
}

/** Render a PDF text item string with highlight ranges applied. */
export function renderPdfTextWithHighlights(
  str: string,
  highlight: PdfItemHighlight | undefined,
): string {
  if (!highlight?.ranges.length) return str;
  const parts: string[] = [];
  let cursor = 0;
  const sorted = [...highlight.ranges].sort((a, b) => a.start - b.start);
  for (const range of sorted) {
    const start = Math.max(0, Math.min(str.length, range.start));
    const end = Math.max(start, Math.min(str.length, range.end));
    if (cursor < start) parts.push(str.slice(cursor, start));
    parts.push(wrapCiteMark(str.slice(start, end), range.isFirst));
    cursor = end;
  }
  if (cursor < str.length) parts.push(str.slice(cursor));
  return parts.join("");
}
