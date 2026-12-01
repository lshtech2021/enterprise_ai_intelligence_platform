"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import type { PDFPageProxy } from "pdfjs-dist";
import {
  CITE_HIGHLIGHT_CLASS,
  CITE_HIGHLIGHT_ID,
  findQuoteInPdfTextItems,
  renderPdfTextWithHighlights,
  type PdfItemHighlight,
} from "@/lib/preview";

import "react-pdf/dist/Page/AnnotationLayer.css";
import "react-pdf/dist/Page/TextLayer.css";

pdfjs.GlobalWorkerOptions.workerSrc = new URL(
  "pdfjs-dist/build/pdf.worker.min.mjs",
  import.meta.url,
).toString();

type Props = {
  fileUrl: string;
  pageNumber: number | null;
  quote?: string | null;
  jumpToken?: number;
};

export function PdfCitationViewer({
  fileUrl,
  pageNumber,
  quote,
  jumpToken = 0,
}: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const targetPage = Math.max(1, pageNumber ?? 1);
  const [numPages, setNumPages] = useState(0);
  const [highlights, setHighlights] = useState<Map<number, PdfItemHighlight>>(
    () => new Map(),
  );
  const [matched, setMatched] = useState<boolean | null>(null);
  const [pageWidth, setPageWidth] = useState(640);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const update = () => setPageWidth(Math.max(280, el.clientWidth - 8));
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const scrollToHighlight = useCallback(() => {
    const root = containerRef.current;
    if (!root) return;
    const mark =
      root.querySelector(`#${CITE_HIGHLIGHT_ID}`) ||
      root.querySelector(`.${CITE_HIGHLIGHT_CLASS}`);
    mark?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, []);

  useEffect(() => {
    // Re-jump when the same citation is clicked again.
    const t = window.setTimeout(scrollToHighlight, 120);
    return () => window.clearTimeout(t);
  }, [jumpToken, scrollToHighlight, matched, highlights, targetPage]);

  const onDocumentLoad = useCallback(({ numPages: n }: { numPages: number }) => {
    setNumPages(n);
  }, []);

  const onTargetPageLoad = useCallback(
    async (page: PDFPageProxy) => {
      try {
        const content = await page.getTextContent();
        const items = content.items
          .map((item) => ("str" in item ? { str: String(item.str ?? "") } : null))
          .filter((x): x is { str: string } => x != null);
        const result = findQuoteInPdfTextItems(items, quote);
        setHighlights(result.byIndex);
        setMatched(result.matched);
        window.setTimeout(scrollToHighlight, 80);
      } catch {
        setHighlights(new Map());
        setMatched(false);
      }
    },
    [quote, scrollToHighlight],
  );

  // Reset match state when quote/page/file changes.
  useEffect(() => {
    setHighlights(new Map());
    setMatched(null);
  }, [fileUrl, quote, targetPage]);

  const textRenderer = useMemo(() => {
    return ({ str, itemIndex }: { str: string; itemIndex: number }) =>
      renderPdfTextWithHighlights(str, highlights.get(itemIndex));
  }, [highlights]);

  const pagesToShow = useMemo(() => {
    if (!numPages) return [targetPage];
    const start = Math.max(1, targetPage - 1);
    const end = Math.min(numPages, targetPage + 1);
    const list: number[] = [];
    for (let p = start; p <= end; p++) list.push(p);
    if (!list.includes(targetPage)) list.push(targetPage);
    return list.sort((a, b) => a - b);
  }, [numPages, targetPage]);

  return (
    <div ref={containerRef} className="bg-surface-muted/40 px-1 py-2">
      {matched === false && (
        <p className="mb-2 px-2 text-xs text-ink-muted">
          Opened page {targetPage}
          {quote ? ", but could not locate the exact quote on the page." : "."}
        </p>
      )}
      <Document
        file={fileUrl}
        onLoadSuccess={onDocumentLoad}
        loading={
          <p className="px-4 py-10 text-center text-sm text-ink-muted">
            Loading PDF…
          </p>
        }
        error={
          <p className="px-4 py-6 text-sm text-status-failed">
            Failed to render PDF.
          </p>
        }
      >
        {pagesToShow.map((p) => (
          <div key={p} data-page={p} className="px-1">
            <Page
              pageNumber={p}
              width={pageWidth}
              renderAnnotationLayer
              renderTextLayer
              customTextRenderer={p === targetPage ? textRenderer : undefined}
              onLoadSuccess={p === targetPage ? onTargetPageLoad : undefined}
              loading=""
            />
          </div>
        ))}
      </Document>
    </div>
  );
}
