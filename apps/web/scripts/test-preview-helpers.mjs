/**
 * Lightweight Node checks for citation quote-matching helpers.
 * Run: node --experimental-strip-types OR via npx tsx importing ../src/lib/preview.ts
 *
 * This file mirrors the critical pure algorithms so CI can assert without a full Jest setup.
 */

function normalizeQuoteText(value) {
  return value.replace(/\s+/g, " ").trim();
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
assert(html.includes("class=\"eaip-cite-hl\""), "html mark has highlight class");

console.log("preview helper checks passed");
