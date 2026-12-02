"use client";

import type { DocumentRecord } from "@/lib/api";

const STATUS_CLASS: Record<string, string> = {
  pending: "bg-amber-50 text-status-pending ring-amber-200",
  processing: "bg-sky-50 text-status-processing ring-sky-200",
  ready: "bg-teal-50 text-status-ready ring-teal-200",
  failed: "bg-red-50 text-status-failed ring-red-200",
};

function formatDate(iso?: string) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

function ingestError(doc: DocumentRecord): string | null {
  const raw = doc.metadata?.ingest_error;
  return typeof raw === "string" && raw.trim() ? raw.trim() : null;
}

type Props = {
  documents: DocumentRecord[];
  loading?: boolean;
  error?: string | null;
  selectedDocumentId?: string | null;
  busyDocumentId?: string | null;
  onDelete?: (doc: DocumentRecord) => void;
  onReingest?: (doc: DocumentRecord) => void;
};

export function DocumentsTable({
  documents,
  loading,
  error,
  selectedDocumentId,
  busyDocumentId,
  onDelete,
  onReingest,
}: Props) {
  if (loading) {
    return (
      <p className="text-sm text-ink-muted py-8 text-center">
        Loading documents…
      </p>
    );
  }

  if (error) {
    return (
      <div
        className="rounded border border-red-200 bg-red-50 px-4 py-3 text-sm text-status-failed"
        role="alert"
      >
        {error}
      </div>
    );
  }

  if (documents.length === 0) {
    return (
      <p className="text-sm text-ink-muted py-8 text-center border border-dashed border-border rounded">
        No documents yet. Upload a file to start ingestion.
      </p>
    );
  }

  const showActions = Boolean(onDelete || onReingest);

  return (
    <div className="overflow-x-auto rounded border border-border">
      <table className="min-w-full text-sm">
        <thead className="bg-surface-muted text-left text-ink-muted">
          <tr>
            <th className="px-4 py-2.5 font-medium">Title</th>
            <th className="px-4 py-2.5 font-medium">Type</th>
            <th className="px-4 py-2.5 font-medium">Status</th>
            <th className="px-4 py-2.5 font-medium">Version</th>
            <th className="px-4 py-2.5 font-medium">Created</th>
            {showActions && (
              <th className="px-4 py-2.5 font-medium">Actions</th>
            )}
          </tr>
        </thead>
        <tbody className="divide-y divide-border bg-surface-raised">
          {documents.map((doc) => {
            const statusKey = (doc.status || "pending").toLowerCase();
            const badge =
              STATUS_CLASS[statusKey] ??
              "bg-slate-50 text-ink-muted ring-slate-200";
            const selected = selectedDocumentId === doc.id;
            const busy = busyDocumentId === doc.id;
            const canRetry =
              statusKey === "failed" || statusKey === "pending";
            const err = statusKey === "failed" ? ingestError(doc) : null;
            return (
              <tr
                key={doc.id}
                id={selected ? `document-row-${doc.id}` : undefined}
                className={
                  selected
                    ? "bg-accent-muted/50 ring-1 ring-inset ring-accent/30"
                    : "hover:bg-surface-muted/60"
                }
              >
                <td className="px-4 py-2.5 text-ink font-medium">
                  {doc.title}
                  {selected && (
                    <span className="ml-2 text-xs font-normal text-accent">
                      cited
                    </span>
                  )}
                  {err && (
                    <p
                      className="mt-1 max-w-md text-xs font-normal text-status-failed line-clamp-2"
                      title={err}
                    >
                      {err}
                    </p>
                  )}
                </td>
                <td className="px-4 py-2.5 text-ink-muted">{doc.mime_type}</td>
                <td className="px-4 py-2.5">
                  <span
                    className={`inline-flex rounded px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${badge}`}
                  >
                    {doc.status}
                  </span>
                </td>
                <td className="px-4 py-2.5 text-ink-muted">{doc.version}</td>
                <td className="px-4 py-2.5 text-ink-muted">
                  {formatDate(doc.created_at)}
                </td>
                {showActions && (
                  <td className="px-4 py-2.5">
                    <div className="flex flex-wrap gap-2">
                      {onReingest && canRetry && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => onReingest(doc)}
                          className="text-xs font-medium text-accent hover:underline disabled:opacity-50"
                        >
                          {busy ? "Working…" : "Retry ingest"}
                        </button>
                      )}
                      {onDelete && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => onDelete(doc)}
                          className="text-xs font-medium text-status-failed hover:underline disabled:opacity-50"
                        >
                          Delete
                        </button>
                      )}
                    </div>
                  </td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
