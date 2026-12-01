export type PreviewKind = "pdf" | "html" | "docx" | "other";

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
    // .doc (legacy) will still map here by mime; mammoth only handles docx well.
    return "docx";
  }
  return "other";
}

export function highlightHtml(html: string, quote?: string | null): string {
  const needle = (quote || "").trim();
  if (!needle || needle.length < 8) return html;
  // Escape regex special chars in the quote.
  const escaped = needle.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  try {
    return html.replace(
      new RegExp(escaped, "i"),
      (match) =>
        `<mark style="background:#fde68a;color:inherit;padding:0 2px;border-radius:2px">${match}</mark>`,
    );
  } catch {
    return html;
  }
}
