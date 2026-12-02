"use client";

import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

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

type ExcerptMode = "preview" | "source";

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

function ModeToggle({
  mode,
  onChange,
}: {
  mode: ExcerptMode;
  onChange: (mode: ExcerptMode) => void;
}) {
  return (
    <div
      className="inline-flex rounded border border-border bg-surface-raised p-0.5 text-[11px]"
      role="group"
      aria-label="Excerpt display mode"
    >
      {(
        [
          ["preview", "Preview"],
          ["source", "Source"],
        ] as const
      ).map(([value, label]) => {
        const active = mode === value;
        return (
          <button
            key={value}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(value)}
            className={`rounded px-2 py-0.5 font-medium transition-colors ${
              active
                ? "bg-accent-muted text-accent"
                : "text-ink-subtle hover:text-ink"
            }`}
          >
            {label}
          </button>
        );
      })}
    </div>
  );
}

function MarkdownPreview({ content }: { content: string }) {
  return (
    <div className="eaip-md-preview text-sm leading-relaxed text-ink">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
    </div>
  );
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
  const [mode, setMode] = useState<ExcerptMode>("preview");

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

  const body = content || "No excerpt text is available for this citation.";
  const highlighted =
    mode === "source" && pageContent && content
      ? highlightExcerpt(pageContent, content)
      : null;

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
          <div className="flex shrink-0 items-center gap-2">
            <ModeToggle mode={mode} onChange={setMode} />
            {onClear && (
              <button
                type="button"
                onClick={onClear}
                className="text-xs text-ink-subtle hover:text-ink hover:underline"
              >
                Clear
              </button>
            )}
          </div>
        </div>
      )}
      {compact && (
        <div className="mb-2 flex items-center justify-between gap-2">
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ink-subtle">
            Cited excerpt
            {pageNumber != null ? ` · p.${pageNumber}` : ""}
          </p>
          <ModeToggle mode={mode} onChange={setMode} />
        </div>
      )}

      <div className={compact ? "" : "mt-3"}>
        {mode === "preview" ? (
          <MarkdownPreview content={body} />
        ) : highlighted ? (
          <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink">
            {highlighted.before}
            <mark className="rounded bg-amber-200/80 px-0.5 text-ink">
              {highlighted.match}
            </mark>
            {highlighted.after}
          </p>
        ) : (
          <blockquote className="border-l-2 border-accent pl-3 text-sm leading-relaxed text-ink whitespace-pre-wrap">
            {body}
          </blockquote>
        )}
      </div>
    </aside>
  );
}
