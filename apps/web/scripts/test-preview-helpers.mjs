/**
 * Lightweight Node checks for citation quote-matching helpers.
 * Run: npm run test:preview
 *
 * Mirrors critical pure algorithms so CI can assert without a full Jest setup.
 */

function normalizeQuoteText(value) {
  return value.replace(/[\s\u00a0\u202f]+/g, " ").trim();
}

function findNormalizedQuoteIndex(haystack, quote) {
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

function findQuoteInPdfTextItems(items, quote) {
  const byIndex = new Map();
  if (!items.length) return { matched: false, byIndex };

  const normChars = [];
  const normMap = [];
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
      existing.ranges.push({ start: rawOffset, end: rawOffset + 1, isFirst: false });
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

function highlightHtml(html, quote) {
  const needle = normalizeQuoteText(quote || "");
  if (needle.length < 8) return html;
  const escaped = needle.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  let used = false;
  return html.replace(new RegExp(escaped, "i"), (match) => {
    if (used) return match;
    used = true;
    return `<mark id="eaip-cite-hl" class="eaip-cite-hl">${match}</mark>`;
  });
}

function extractCiteSearchPhrases(quote) {
  if (!quote) return [];
  const phrases = [];
  const seen = new Set();

  const add = (raw) => {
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

  add(quote.replace(/\|/g, " "));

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

function injectCiteHighlightStyles(html) {
  const styleTag = `<style id="eaip-cite-style">mark.eaip-cite-hl{}</style>`;
  if (/<\/head>/i.test(html)) {
    return html.replace(/<\/head>/i, `${styleTag}</head>`);
  }
  return `${styleTag}${html}`;
}

function assert(cond, msg) {
  if (!cond) throw new Error(msg);
}

// --- tests ---
assert(
  findNormalizedQuoteIndex("Hello warehouse fill rate dropped", "fill rate dropped")
    ?.start === 16,
  "normalized index finds quote",
);

const items = [
  { str: "Warehouse " },
  { str: "fill " },
  { str: "rate dropped due to delays." },
];
const result = findQuoteInPdfTextItems(items, "fill rate dropped");
assert(result.matched, "pdf items match across spans");
assert(result.byIndex.has(1) && result.byIndex.has(2), "covers item indexes");

const html = highlightHtml("<p>Alpha fill rate dropped omega</p>", "fill rate dropped");
assert(html.includes('id="eaip-cite-hl"'), "html gets anchored mark");
assert(html.includes('class="eaip-cite-hl"'), "html mark has highlight class");

const mdQuote = `| Services (1) | 123,301 | 109,158 |
| Total net sales | $ | 478,834 |

(1)Services net sales include amortization of the deferred value of services bundled in the sales price of certain products.

iPhone

iPhone net sales increased during 2026 compared to 2025 due to higher net sales of Pro models.

Mac`;

const phrases = extractCiteSearchPhrases(mdQuote);
assert(
  phrases.some((p) =>
    /iPhone net sales increased during 2026 compared to 2025/i.test(p),
  ),
  "extracts iPhone prose sentence from markdown table chunk",
);
assert(
  phrases.some((p) => /Services net sales include amortization/i.test(p)),
  "extracts footnote prose from markdown chunk",
);
assert(
  !phrases.some((p) => p.includes("|")),
  "phrases do not retain markdown pipes",
);

// Simulate XBRL-ish HTML where the quote is split across tags + NBSP
const xbrlHaystack = normalizeQuoteText(
  "iPhone\u00a0net sales increased during 2026 compared to 2025 due to higher net sales of Pro models.",
);
const prose = phrases.find((p) =>
  /^iPhone net sales increased during 2026 compared to 2025/i.test(p),
);
assert(prose, "isolated iPhone sentence is a candidate phrase");
assert(
  findNormalizedQuoteIndex(xbrlHaystack, prose) != null,
  "prose phrase matches NBSP-normalized XBRL text",
);

const withStyle = injectCiteHighlightStyles(
  "<html><head><title>x</title></head><body>hi</body></html>",
);
assert(withStyle.includes('id="eaip-cite-style"'), "injects style into head");

console.log("preview helper checks passed");
