"use client";

import { useCallback, useEffect, useState } from "react";
import { DocumentUploader } from "@/components/DocumentUploader";
import { DocumentsTable } from "@/components/DocumentsTable";
import { useAuth } from "@/components/DevAuthProvider";
import type { DocumentRecord } from "@/lib/api";

export default function DocumentsPage() {
  const { api, identity } = useAuth();
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await api.listDocuments();
      setDocuments(list);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load documents. Is the API running?",
      );
      setDocuments([]);
    } finally {
      setLoading(false);
    }
  }, [api]);

  useEffect(() => {
    void load();
  }, [load, identity.workspaceId]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-2xl text-ink">Documents</h1>
        <p className="mt-1 text-sm text-ink-muted">
          Upload operational files and track ingestion status for the current
          workspace.
        </p>
      </div>
      <DocumentUploader onUploaded={load} />
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-sm font-medium text-ink">Ingestion status</h2>
        <button
          type="button"
          onClick={() => void load()}
          className="text-sm text-accent hover:underline"
        >
          Refresh
        </button>
      </div>
      <DocumentsTable documents={documents} loading={loading} error={error} />
    </div>
  );
}
