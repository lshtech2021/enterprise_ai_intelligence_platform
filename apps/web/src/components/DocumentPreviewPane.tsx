"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import mammoth from "mammoth";
import { useAuth } from "./DevAuthProvider";
import { CitationPanel } from "./CitationPanel";
import { PdfCitationViewer } from "./PdfCitationViewer";
import type { SelectedCitation } from "@/lib/api";
import {
  CITE_HIGHLIGHT_CLASS,
  CITE_HIGHLIGHT_ID,
  detectPreviewKind,
  highlightDocumentQuote,
  highlightHtml,
  injectCiteHighlightStyles,
} from "@/lib/preview";

type Props = {
  citation: SelectedCitation | null;
  onClear: () => void;
  showBack?: boolean;
  /** Incremented on each citation click so jump re-runs for the same cite. */
  jumpToken?: number;
};

function scrollToCiteMark(
  root: ParentNode | Document | null | undefined,
  behavior: ScrollBehavior = "smooth",
) {
  if (!root) return;
  const mark =
    root.querySelector(`#${CITE_HIGHLIGHT_ID}`) ||
    root.querySelector(`.${CITE_HIGHLIGHT_CLASS}`);
  mark?.scrollIntoView({ block: "center", behavior });
}

export function DocumentPreviewPane({
  citation,
  onClear,
  showBack = false,
  jumpToken = 0,
}: Props) {
  const { api } = useAuth();
  const htmlIframeRef = useRef<HTMLIFrameElement>(null);
  const docxContainerRef = useRef<HTMLDivElement>(null);
  const activeQuoteRef = useRef("");

  const [excerptContent, setExcerptContent] = useState("");
  const [excerptPageContent, setExcerptPageContent] = useState<string | null>(
    null,
  );
  const [excerptSection, setExcerptSection] = useState<string | null>(null);
  const [excerptTitle, setExcerptTitle] = useState<string | null>(null);
  const [excerptPage, setExcerptPage] = useState<number | null>(null);
  const [excerptLoading, setExcerptLoading] = useState(false);
  const [excerptError, setExcerptError] = useState<string | null>(null);

  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [mimeType, setMimeType] = useState("");
  const [filename, setFilename] = useState<string | null>(null);
  const [htmlSrcDoc, setHtmlSrcDoc] = useState<string | null>(null);
  const [docxHtml, setDocxHtml] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);

  const activeQuote =
    excerptContent || citation?.quote || "";
  activeQuoteRef.current = activeQuote;

  useEffect(() => {
    if (!citation) {
      setExcerptContent("");
      setExcerptPageContent(null);
      setExcerptSection(null);
      setExcerptTitle(null);
      setExcerptPage(null);
      setExcerptError(null);
      setExcerptLoading(false);
      return;
    }
    let cancelled = false;
    setExcerptLoading(true);
    setExcerptError(null);
    (async () => {
      try {
        const data = await api.getDocumentExcerpt(citation.documentId, {
          page: citation.pageNumber,
          chunkId: citation.chunkId,
        });
        if (cancelled) return;
        setExcerptTitle(data.document_title);
        setExcerptPage(data.page_number);
        setExcerptSection(data.section_path ?? null);
        setExcerptPageContent(data.page_content ?? null);
        setExcerptContent(data.content || citation.quote || "");
      } catch (err) {
        if (cancelled) return;
        if (citation.quote) {
          setExcerptTitle(citation.documentTitle ?? "Document");
          setExcerptPage(citation.pageNumber);
          setExcerptContent(citation.quote);
          setExcerptError(null);
        } else {
          setExcerptError(
            err instanceof Error ? err.message : "Failed to load excerpt",
          );
        }
      } finally {
        if (!cancelled) setExcerptLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [api, citation]);

  useEffect(() => {
    if (!citation) {
      setObjectUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return null;
      });
      setHtmlSrcDoc(null);
      setDocxHtml(null);
      setPreviewError(null);
      setPreviewLoading(false);
      return;
    }

    let cancelled = false;
    let localUrl: string | null = null;
    setPreviewLoading(true);
    setPreviewError(null);
    setHtmlSrcDoc(null);
    setDocxHtml(null);

    (async () => {
      try {
        const content = await api.getDocumentContent(citation.documentId);
        if (cancelled) {
          URL.revokeObjectURL(content.objectUrl);
          return;
        }
        localUrl = content.objectUrl;
        setObjectUrl((prev) => {
          if (prev) URL.revokeObjectURL(prev);
          return content.objectUrl;
        });
        setMimeType(content.mimeType);
        setFilename(content.filename);

        const kind = detectPreviewKind(content.mimeType, content.filename);
        const quote = citation.quote || "";
        if (kind === "html") {
          const raw = await content.blob.text();
          if (cancelled) return;
          // Do not string-highlight XBRL/HTML — tags break the quote.
          // Styles are injected so DOM marks are visible inside the iframe.
          setHtmlSrcDoc(injectCiteHighlightStyles(raw));
        } else if (kind === "docx") {
          const result = await mammoth.convertToHtml({
            arrayBuffer: await content.blob.arrayBuffer(),
          });
          if (cancelled) return;
          setDocxHtml(highlightHtml(result.value, quote));
        }
      } catch (err) {
        if (cancelled) return;
        setPreviewError(
          err instanceof Error ? err.message : "Failed to load document",
        );
      } finally {
        if (!cancelled) setPreviewLoading(false);
      }
    })();

    return () => {
      cancelled = true;
      if (localUrl) URL.revokeObjectURL(localUrl);
    };
  }, [api, citation]);

  const applyHtmlCiteHighlight = (behavior: ScrollBehavior = "smooth") => {
    const doc = htmlIframeRef.current?.contentDocument;
    if (!doc?.body) return false;
    const matched = highlightDocumentQuote(doc, activeQuoteRef.current);
    if (matched) scrollToCiteMark(doc, behavior);
    return matched;
  };

  // DOM-highlight + jump for HTML when iframe content / quote / jumpToken changes.
  useEffect(() => {
    if (!citation) return;
    const kind = detectPreviewKind(mimeType, filename);
    if (kind !== "html" || !htmlSrcDoc) return;
    const t = window.setTimeout(() => {
      applyHtmlCiteHighlight("smooth");
    }, 80);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- applyHtmlCiteHighlight closes over refs
  }, [citation, jumpToken, mimeType, filename, htmlSrcDoc, activeQuote]);

  // Jump to highlight for DOCX when content or jumpToken changes.
  useEffect(() => {
    if (!citation) return;
    const kind = detectPreviewKind(mimeType, filename);
    if (kind !== "docx") return;
    const t = window.setTimeout(() => {
      const root = docxContainerRef.current;
      if (root && activeQuoteRef.current) {
        highlightDocumentQuote(root.ownerDocument, activeQuoteRef.current, root);
      }
      scrollToCiteMark(root, "smooth");
    }, 80);
    return () => window.clearTimeout(t);
  }, [citation, jumpToken, mimeType, filename, docxHtml, activeQuote]);

  const kind = useMemo(
    () => detectPreviewKind(mimeType, filename),
    [mimeType, filename],
  );

  if (!citation) {
    return (
      <aside className="flex h-full min-h-[280px] flex-col items-center justify-center rounded-lg border border-dashed border-border bg-surface-raised/70 px-6 text-center">
        <p className="font-serif text-lg text-ink">Source preview</p>
        <p className="mt-2 max-w-xs text-sm text-ink-muted">
          Select a citation in the research report to preview the HTML, PDF, or
          DOCX source beside the chat.
        </p>
      </aside>
    );
  }

  const title = excerptTitle || citation.documentTitle || "Document";
  const page = excerptPage ?? citation.pageNumber;
  const quote = activeQuote;

  return (
    <aside
      className="flex h-full min-h-0 flex-col overflow-hidden rounded-lg border border-border bg-surface-raised shadow-sm"
      aria-label="Document preview"
    >
      <div className="flex items-start justify-between gap-3 border-b border-border px-4 py-3">
        <div className="min-w-0">
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ink-subtle">
            Source
          </p>
          <h3 className="mt-0.5 truncate font-serif text-base text-ink">
            {title}
          </h3>
          <p className="text-xs text-ink-muted">
            {page != null ? `Page ${page}` : "Page unknown"}
            {filename ? ` · ${filename}` : ""}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {showBack && (
            <button
              type="button"
              onClick={onClear}
              className="rounded-md px-2 py-1 text-xs text-ink-muted hover:bg-surface-muted hover:text-ink"
            >
              Back
            </button>
          )}
          <button
            type="button"
            onClick={onClear}
            className="rounded-md px-2 py-1 text-xs text-ink-subtle hover:bg-surface-muted hover:text-ink"
          >
            Clear
          </button>
        </div>
      </div>

      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-3">
        <CitationPanel
          compact
          documentTitle={title}
          pageNumber={page}
          sectionPath={excerptSection}
          content={quote}
          pageContent={excerptPageContent}
          loading={excerptLoading}
          error={excerptError}
        />

        <div className="overflow-hidden rounded-md border border-border bg-white">
          {previewLoading && (
            <p className="px-4 py-10 text-center text-sm text-ink-muted">
              Loading file preview…
            </p>
          )}
          {previewError && !previewLoading && (
            <p className="px-4 py-6 text-sm text-status-failed" role="alert">
              {previewError}
            </p>
          )}
          {!previewLoading && !previewError && kind === "pdf" && objectUrl && (
            <PdfCitationViewer
              fileUrl={objectUrl}
              pageNumber={page}
              quote={quote}
              jumpToken={jumpToken}
            />
          )}
          {!previewLoading &&
            !previewError &&
            kind === "html" &&
            htmlSrcDoc && (
              <iframe
                ref={htmlIframeRef}
                title={`HTML preview: ${title}`}
                srcDoc={htmlSrcDoc}
                sandbox="allow-same-origin"
                className="h-[min(70vh,640px)] w-full bg-white"
                onLoad={() => applyHtmlCiteHighlight("smooth")}
              />
            )}
          {!previewLoading && !previewError && kind === "docx" && (
            <div
              ref={docxContainerRef}
              className="prose prose-sm max-w-none px-4 py-3 text-ink"
              dangerouslySetInnerHTML={{
                __html:
                  docxHtml ||
                  "<p class='text-ink-muted'>Unable to render this DOCX file.</p>",
              }}
            />
          )}
          {!previewLoading && !previewError && kind === "other" && (
            <div className="space-y-2 px-4 py-6 text-sm text-ink-muted">
              <p>
                Inline preview is not available for this file type (
                {mimeType || "unknown"}). The cited excerpt is shown above.
              </p>
              {objectUrl && (
                <a
                  href={objectUrl}
                  download={filename ?? undefined}
                  className="inline-flex text-accent hover:underline"
                >
                  Download original
                </a>
              )}
            </div>
          )}
        </div>
      </div>
    </aside>
  );
}
