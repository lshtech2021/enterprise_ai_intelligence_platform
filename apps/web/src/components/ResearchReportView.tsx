"use client";

import type { ReactNode } from "react";
import type { Citation, ResearchReport, SelectedCitation } from "@/lib/api";

type Props = {
  report: ResearchReport;
  onSelectCitation?: (citation: SelectedCitation) => void;
  selectedCitation?: SelectedCitation | null;
  /** When false, citation buttons stay in-page (Dashboard split). Default true keeps Documents deep links. */
  linkToDocuments?: boolean;
};

function toSelected(c: Citation): SelectedCitation {
  return {
    documentId: String(c.document_id),
    documentTitle: c.document_title,
    pageNumber: c.page_number ?? null,
    chunkId: c.chunk_id ?? null,
    quote: c.snippet ?? c.quote ?? null,
  };
}

function citationKey(c: Citation, index: number): string {
  return c.chunk_id
    ? `${c.document_id}:${c.chunk_id}`
    : `${c.document_id}:${c.page_number ?? "?"}:${index}`;
}

export function ResearchReportView({
  report,
  onSelectCitation,
  selectedCitation,
  linkToDocuments = true,
}: Props) {
  const seenCitations = new Set<string>();
  const citations = (report.citations ?? []).filter((citation, index) => {
    const identity = citationKey(citation, index);
    if (seenCitations.has(identity)) return false;
    seenCitations.add(identity);
    return true;
  });

  return (
    <article className="space-y-4 rounded-lg border border-border bg-surface-raised p-5 shadow-sm">
      <header>
        <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ink-subtle">
          Research report
        </p>
        <h3 className="mt-1 font-serif text-xl text-ink">
          {report.title ?? report.question}
        </h3>
        {report.title && report.question !== report.title && (
          <p className="mt-1 text-sm text-ink-muted">{report.question}</p>
        )}
      </header>

      {report.summary && (
        <p className="text-sm leading-relaxed text-ink">{report.summary}</p>
      )}

      {report.sections && report.sections.length > 0 ? (
        <div className="space-y-4">
          {report.sections.map((section, index) => (
            <section key={`${section.heading}-${index}`}>
              <h4 className="mb-1 text-sm font-medium text-ink">
                {section.heading}
              </h4>
              <div className="whitespace-pre-wrap text-sm leading-relaxed text-ink">
                {section.body}
              </div>
            </section>
          ))}
        </div>
      ) : (
        <div className="prose-sm whitespace-pre-wrap leading-relaxed text-ink">
          {report.answer}
        </div>
      )}

      {citations.length > 0 && (
        <section>
          <h4 className="mb-2 text-sm font-medium text-ink">Citations</h4>
          <ul className="space-y-2">
            {citations.map((c, i) => {
              const page = c.page_number ?? 1;
              const snippet = c.snippet ?? c.quote;
              const selected =
                selectedCitation?.documentId === String(c.document_id) &&
                (selectedCitation.chunkId
                  ? selectedCitation.chunkId === String(c.chunk_id)
                  : selectedCitation.pageNumber === (c.page_number ?? null));
              const label =
                c.document_title ??
                `Document ${String(c.document_id).slice(0, 8)}…`;

              const className = `text-left font-medium hover:underline ${
                selected ? "text-accent" : "text-accent"
              }`;

              let control: ReactNode;
              if (onSelectCitation) {
                control = (
                  <button
                    type="button"
                    className={className}
                    onClick={() => onSelectCitation(toSelected(c))}
                  >
                    {label}
                  </button>
                );
              } else if (linkToDocuments) {
                const params = new URLSearchParams({
                  doc: String(c.document_id),
                  page: String(page),
                });
                if (c.chunk_id) params.set("chunk", String(c.chunk_id));
                if (snippet) {
                  params.set(
                    "quote",
                    snippet.length > 500 ? `${snippet.slice(0, 500)}…` : snippet,
                  );
                }
                control = (
                  <a href={`/documents?${params.toString()}`} className={className}>
                    {label}
                  </a>
                );
              } else {
                control = <span className="font-medium text-ink">{label}</span>;
              }

              return (
                <li
                  key={`${c.document_id}-${page}-${c.chunk_id ?? "no-chunk"}-${i}`}
                  className={`rounded-md px-2 py-1.5 text-sm ${
                    selected ? "bg-accent-muted/50 ring-1 ring-accent/20" : ""
                  }`}
                >
                  {control}
                  <span className="text-ink-muted"> — page {page}</span>
                  {snippet && (
                    <p className="mt-0.5 line-clamp-2 text-ink-subtle">
                      {snippet}
                    </p>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </article>
  );
}
