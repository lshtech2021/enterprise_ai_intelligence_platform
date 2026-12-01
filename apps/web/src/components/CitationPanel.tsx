"use client";

type Props = {
  documentTitle?: string | null;
  pageNumber?: number | null;
  sectionPath?: string | null;
  content: string;
  pageContent?: string | null;
  loading?: boolean;
  error?: string | null;
  onClear?: () => void;
  /** Hide title chrome when embedded inside DocumentPreviewPane */
  compact?: boolean;
};

function highlightExcerpt(pageContent: string, excerpt: string) {
  const needle = excerpt.trim();
  if (!needle || !pageContent.includes(needle)) {
    return null;
  }
  const start = pageContent.indexOf(needle);
  const end = start + needle.length;
  return {
    before: pageContent.slice(0, start),
    match: pageContent.slice(start, end),
    after: pageContent.slice(end),
  };
}

export function CitationPanel({
  documentTitle,
  pageNumber,
  sectionPath,
  content,
  pageContent,
  loading,
  error,
  onClear,
  compact = false,
}: Props) {
  if (loading) {
    return (
      <aside className="rounded border border-accent/30 bg-accent-muted/40 px-4 py-3 text-sm text-ink-muted">
        Loading citation…
      </aside>
    );
  }

  if (error) {
    return (
      <aside
        className="rounded border border-red-200 bg-red-50 px-4 py-3 text-sm text-status-failed"
        role="alert"
      >
        {error}
      </aside>
    );
  }

  const highlighted =
    pageContent && content ? highlightExcerpt(pageContent, content) : null;

  return (
    <aside
      id="citation-panel"
      className="scroll-mt-24 rounded border border-accent/40 bg-accent-muted/30 p-4"
      aria-label="Cited document excerpt"
    >
      {!compact && (
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-xs uppercase tracking-wide text-ink-subtle">
              Cited excerpt
            </p>
            <h3 className="mt-1 font-serif text-lg text-ink">
              {documentTitle || "Document"}
            </h3>
            <p className="mt-1 text-xs text-ink-muted">
              {pageNumber != null ? `Page ${pageNumber}` : "Page unknown"}
              {sectionPath ? ` · ${sectionPath}` : ""}
            </p>
          </div>
          {onClear && (
            <button
              type="button"
              onClick={onClear}
              className="shrink-0 text-xs text-ink-subtle hover:text-ink hover:underline"
            >
              Clear
            </button>
          )}
        </div>
      )}
      {compact && (
        <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.08em] text-ink-subtle">
          Cited excerpt
          {pageNumber != null ? ` · p.${pageNumber}` : ""}
        </p>
      )}

      {highlighted ? (
        <p
          className={`${compact ? "" : "mt-3 "}whitespace-pre-wrap text-sm leading-relaxed text-ink`}
        >
          {highlighted.before}
          <mark className="rounded bg-amber-200/80 px-0.5 text-ink">
            {highlighted.match}
          </mark>
          {highlighted.after}
        </p>
      ) : (
        <blockquote
          className={`${compact ? "" : "mt-3 "}border-l-2 border-accent pl-3 text-sm leading-relaxed text-ink whitespace-pre-wrap`}
        >
          {content || "No excerpt text is available for this citation."}
        </blockquote>
      )}
    </aside>
  );
}
