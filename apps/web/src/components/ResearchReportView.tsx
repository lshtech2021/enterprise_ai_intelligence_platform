"use client";

import type { ResearchReport } from "@/lib/api";

type Props = {
  report: ResearchReport;
};

export function ResearchReportView({ report }: Props) {
  const seenCitations = new Set<string>();
  const citations = (report.citations ?? []).filter((citation, index) => {
    // Older reports may repeat the same chunk; render each source once.
    const identity = citation.chunk_id
      ? `${citation.document_id}:${citation.chunk_id}`
      : `${citation.document_id}:${citation.page_number ?? "?"}:${index}`;
    if (seenCitations.has(identity)) {
      return false;
    }
    seenCitations.add(identity);
    return true;
  });

  return (
    <article className="rounded border border-border bg-surface-raised p-5 space-y-4">
      <header>
        <p className="text-xs uppercase tracking-wide text-ink-subtle">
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
        <p className="text-sm text-ink leading-relaxed">{report.summary}</p>
      )}

      {report.sections && report.sections.length > 0 ? (
        <div className="space-y-4">
          {report.sections.map((section, index) => (
            <section key={`${section.heading}-${index}`}>
              <h4 className="text-sm font-medium text-ink mb-1">
                {section.heading}
              </h4>
              <div className="text-sm text-ink whitespace-pre-wrap leading-relaxed">
                {section.body}
              </div>
            </section>
          ))}
        </div>
      ) : (
        <div className="prose-sm text-ink whitespace-pre-wrap leading-relaxed">
          {report.answer}
        </div>
      )}

      {citations.length > 0 && (
        <section>
          <h4 className="text-sm font-medium text-ink mb-2">Citations</h4>
          <ul className="space-y-2">
            {citations.map((c, i) => {
              const page = c.page_number ?? 1;
              const snippet = c.snippet ?? c.quote;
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
              const href = `/documents?${params.toString()}`;
              const label =
                c.document_title ??
                `Document ${String(c.document_id).slice(0, 8)}…`;
              return (
                <li
                  key={`${c.document_id}-${page}-${c.chunk_id ?? "no-chunk"}-${i}`}
                  className="text-sm"
                >
                  <a
                    href={href}
                    className="text-accent hover:underline font-medium"
                  >
                    {label}
                  </a>
                  <span className="text-ink-muted"> — page {page}</span>
                  {snippet && (
                    <p className="mt-0.5 text-ink-subtle line-clamp-2">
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
