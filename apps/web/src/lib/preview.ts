export type PreviewKind = "pdf" | "html" | "docx" | "other";

export const CITE_HIGHLIGHT_ID = "eaip-cite-hl";
export const CITE_HIGHLIGHT_CLASS = "eaip-cite-hl";

const CITE_HIGHLIGHT_CSS = `
mark.${CITE_HIGHLIGHT_CLASS}, .${CITE_HIGHLIGHT_CLASS} {
  background: rgba(251, 191, 36, 0.55);
  color: inherit;
  border: 1.5px solid #d97706;
  border-radius: 3px;
  padding: 0 2px;
  box-decoration-break: clone;
  -webkit-box-decoration-break: clone;
  box-shadow: 0 0 0 2px rgba(251, 191, 36, 0.25);
}
`.trim();

/** DOM NodeFilter constants (avoid relying on a global missing in Node/SSR). */
const NF = {
  SHOW_TEXT: 4,
  FILTER_ACCEPT: 1,
  FILTER_REJECT: 2,
} as const;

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

/** Collapse whitespace (incl. NBSP) for tolerant quote matching. */
export function normalizeQuoteText(value: string): string {
  return value.replace(/[\s\u00a0\u202f]+/g, " ").trim();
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
 * Best-effort string highlight for simple HTML (e.g. mammoth DOCX output)
 * where the quote appears as contiguous text in the markup.
 */
export function highlightHtml(html: string, quote?: string | null): string {
  const needle = normalizeQuoteText(quote || "");
  if (needle.length < 8) return html;

  const escaped = needle.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  try {
    let used = false;
    const replaced = html.replace(new RegExp(escaped, "i"), (match) => {
      if (used) return match;
      used = true;
      return wrapCiteMark(match, true);
    });
    if (used) return replaced;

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

/** Inject cite-highlight CSS into an HTML document string (for iframe srcDoc). */
export function injectCiteHighlightStyles(html: string): string {
  const styleTag = `<style id="eaip-cite-style">${CITE_HIGHLIGHT_CSS}</style>`;
  if (/<\/head>/i.test(html)) {
    return html.replace(/<\/head>/i, `${styleTag}</head>`);
  }
  if (/<body\b/i.test(html)) {
    return html.replace(/<body\b[^>]*>/i, (m) => `${m}${styleTag}`);
  }
  return `${styleTag}${html}`;
}

/**
 * Pull searchable phrases from a markdown citation chunk.
 * Docling/ingestion often emits Markdown tables (`| col |`) that never appear
 * as contiguous strings in raw HTML/XBRL — prefer prose sentences.
 */
export function extractCiteSearchPhrases(
  quote: string | null | undefined,
): string[] {
  if (!quote) return [];
  const phrases: string[] = [];
  const seen = new Set<string>();

  const add = (raw: string) => {
    const n = normalizeQuoteText(raw);
    if (n.length < 12) return;
    const letters = (n.match(/[a-zA-Z]/g) || []).length;
    if (letters < 10) return;
    const key = n.toLowerCase();
    if (seen.has(key)) return;
    seen.add(key);
    phrases.push(n);
  };

  for (const line of quote.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed || /^[\s|:\-]+$/.test(trimmed)) continue;

    const cells = trimmed
      .replace(/^\|/, "")
      .replace(/\|$/, "")
      .split("|")
      .map((c) => c.trim())
      .filter((c, i, arr) => Boolean(c) && c !== arr[i - 1]);

    add(cells.join(" "));
  }

  // Whole quote with pipes stripped (catches single-line chunks).
  add(quote.replace(/\|/g, " "));

  // Sentence-sized slices from the longest phrase for progressive match.
  const longest = phrases.reduce(
    (best, p) => (p.length > best.length ? p : best),
    "",
  );
  if (longest.length > 80) {
    for (const sentence of longest.split(/(?<=[.!?])\s+/)) {
      add(sentence);
    }
  }

  phrases.sort((a, b) => b.length - a.length);
  return phrases.slice(0, 16);
}

function isHiddenElement(el: Element | null): boolean {
  if (!el) return false;
  if (el.hasAttribute("hidden")) return true;
  const style = el.getAttribute("style") || "";
  if (/display\s*:\s*none/i.test(style)) return true;
  if (/visibility\s*:\s*hidden/i.test(style)) return true;
  return false;
}

export function ensureCiteHighlightStyles(doc: Document): void {
  if (doc.getElementById("eaip-cite-style")) return;
  const style = doc.createElement("style");
  style.id = "eaip-cite-style";
  style.textContent = CITE_HIGHLIGHT_CSS;
  (doc.head || doc.documentElement || doc.body)?.appendChild(style);
}

export function clearCiteHighlights(root: ParentNode | Document): void {
  const scope: ParentNode = root;
  const marks = scope.querySelectorAll(`mark.${CITE_HIGHLIGHT_CLASS}`);
  marks.forEach((mark) => {
    const parent = mark.parentNode;
    if (!parent) return;
    while (mark.firstChild) parent.insertBefore(mark.firstChild, mark);
    parent.removeChild(mark);
    parent.normalize();
  });
}

type NormMapEntry = { nodeIndex: number; rawOffset: number };

function buildNormalizedTextMap(nodes: Text[]): {
  haystack: string;
  normMap: NormMapEntry[];
} {
  const normChars: string[] = [];
  const normMap: NormMapEntry[] = [];
  let lastWasSpace = true;

  nodes.forEach((node, nodeIndex) => {
    const raw = node.data ?? "";
    for (let i = 0; i < raw.length; i++) {
      const ch = raw[i];
      if (/[\s\u00a0\u202f]/.test(ch)) {
        if (!lastWasSpace && normChars.length > 0) {
          normChars.push(" ");
          normMap.push({ nodeIndex, rawOffset: i });
          lastWasSpace = true;
        }
      } else {
        normChars.push(ch.toLowerCase());
        normMap.push({ nodeIndex, rawOffset: i });
        lastWasSpace = false;
      }
    }
  });

  while (normChars.length && normChars[normChars.length - 1] === " ") {
    normChars.pop();
    normMap.pop();
  }

  return { haystack: normChars.join(""), normMap };
}

function wrapTextNodeRange(
  doc: Document,
  textNode: Text,
  start: number,
  end: number,
  isFirst: boolean,
): void {
  const text = textNode.data;
  const safeStart = Math.max(0, Math.min(text.length, start));
  const safeEnd = Math.max(safeStart, Math.min(text.length, end));
  if (safeStart >= safeEnd) return;

  const before = text.slice(0, safeStart);
  const mid = text.slice(safeStart, safeEnd);
  const after = text.slice(safeEnd);

  const mark = doc.createElement("mark");
  mark.className = CITE_HIGHLIGHT_CLASS;
  if (isFirst) mark.id = CITE_HIGHLIGHT_ID;
  mark.textContent = mid;

  const parent = textNode.parentNode;
  if (!parent) return;
  if (before) parent.insertBefore(doc.createTextNode(before), textNode);
  parent.insertBefore(mark, textNode);
  if (after) parent.insertBefore(doc.createTextNode(after), textNode);
  parent.removeChild(textNode);
}

/**
 * Highlight citation text inside a live Document (iframe contentDocument or
 * a DOCX container's owner document scoped via TreeWalker root).
 * Walks visible text nodes so matches work across XBRL/HTML tag boundaries.
 */
export function highlightDocumentQuote(
  doc: Document,
  quote: string | null | undefined,
  root?: Element | null,
): boolean {
  const scope = root || doc.body;
  if (!scope) return false;

  ensureCiteHighlightStyles(doc);
  clearCiteHighlights(scope);

  const phrases = extractCiteSearchPhrases(quote);
  if (!phrases.length) return false;

  const nodes: Text[] = [];
  const walker = doc.createTreeWalker(scope, NF.SHOW_TEXT, {
    acceptNode(node) {
      const parent = (node as Text).parentElement;
      if (!parent) return NF.FILTER_REJECT;
      const tag = parent.tagName.toLowerCase();
      if (
        tag === "script" ||
        tag === "style" ||
        tag === "noscript" ||
        tag === "textarea"
      ) {
        return NF.FILTER_REJECT;
      }
      let el: Element | null = parent;
      while (el && el !== scope) {
        if (isHiddenElement(el)) return NF.FILTER_REJECT;
        el = el.parentElement;
      }
      if (!node.textContent?.replace(/[\s\u00a0]+/g, "")) {
        return NF.FILTER_REJECT;
      }
      return NF.FILTER_ACCEPT;
    },
  });

  let current: Node | null;
  while ((current = walker.nextNode())) {
    nodes.push(current as Text);
  }
  if (!nodes.length) return false;

  const { haystack, normMap } = buildNormalizedTextMap(nodes);
  if (!haystack) return false;

  let found: { start: number; end: number; needle: string } | null = null;
  for (const phrase of phrases) {
    found = findNormalizedQuoteIndex(haystack, phrase);
    if (found) break;
  }
  if (!found) return false;

  // Merge normalized char hits into a single raw [start, end) per text node.
  const byNode = new Map<number, { start: number; end: number }>();
  for (let n = found.start; n < found.end && n < normMap.length; n++) {
    const { nodeIndex, rawOffset } = normMap[n];
    const existing = byNode.get(nodeIndex);
    if (!existing) {
      byNode.set(nodeIndex, { start: rawOffset, end: rawOffset + 1 });
    } else {
      existing.start = Math.min(existing.start, rawOffset);
      existing.end = Math.max(existing.end, rawOffset + 1);
    }
  }

  // Wrap from last node → first so earlier Text node references stay valid.
  const nodeIndexes = [...byNode.keys()].sort((a, b) => b - a);
  const firstNodeIndex = Math.min(...nodeIndexes);

  for (const nodeIndex of nodeIndexes) {
    const textNode = nodes[nodeIndex];
    if (!textNode?.parentNode) continue;
    const range = byNode.get(nodeIndex)!;
    wrapTextNodeRange(
      doc,
      textNode,
      range.start,
      range.end,
      nodeIndex === firstNodeIndex,
    );
  }

  return Boolean(
    doc.getElementById(CITE_HIGHLIGHT_ID) ||
      scope.querySelector(`mark.${CITE_HIGHLIGHT_CLASS}`),
  );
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
  });

  while (normChars.length && normChars[normChars.length - 1] === " ") {
    normChars.pop();
    normMap.pop();
  }

  const haystack = normChars.join("");
  const found = findNormalizedQuoteIndex(haystack, quote);
  if (!found) return { matched: false, byIndex };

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
