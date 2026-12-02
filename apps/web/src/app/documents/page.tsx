"use client";

import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CitationPanel } from "@/components/CitationPanel";
import { DocumentUploader } from "@/components/DocumentUploader";
import { DocumentsTable } from "@/components/DocumentsTable";
import { PageHeader } from "@/components/PageHeader";
import { SectionLabel } from "@/components/SectionLabel";
import { useAuth } from "@/components/DevAuthProvider";
import type { CitationExcerpt, DocumentRecord } from "@/lib/api";

function DocumentsPageInner() {
  const { api, identity } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();

  const selectedDocId = searchParams.get("doc");
  const selectedPage = searchParams.get("page");
  const selectedChunkId = searchParams.get("chunk");
  const fallbackQuote = searchParams.get("quote");

  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyDocumentId, setBusyDocumentId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const [excerpt, setExcerpt] = useState<CitationExcerpt | null>(null);
  const [excerptLoading, setExcerptLoading] = useState(false);
  const [excerptError, setExcerptError] = useState<string | null>(null);

  const pageNumber = useMemo(() => {
    if (!selectedPage) return null;
    const n = Number(selectedPage);
    return Number.isFinite(n) ? n : null;
  }, [selectedPage]);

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

  useEffect(() => {
    if (!selectedDocId) {
      setExcerpt(null);
      setExcerptError(null);
      setExcerptLoading(false);
      return;
    }

    let cancelled = false;
    setExcerptLoading(true);
    setExcerptError(null);

    (async () => {
      try {
        const data = await api.getDocumentExcerpt(selectedDocId, {
          page: pageNumber,
          chunkId: selectedChunkId,
        });
        if (cancelled) return;
        if (!data.content && fallbackQuote) {
          setExcerpt({ ...data, content: fallbackQuote });
        } else {
          setExcerpt(data);
        }
      } catch (err) {
        if (cancelled) return;
        if (fallbackQuote) {
          const match = documents.find((d) => d.id === selectedDocId);
          setExcerpt({
            document_id: selectedDocId,
            document_title: match?.title ?? "Document",
            page_number: pageNumber,
            chunk_id: selectedChunkId,
            content: fallbackQuote,
            page_content: null,
          });
          setExcerptError(null);
        } else {
          setExcerpt(null);
          setExcerptError(
            err instanceof Error
              ? err.message
              : "Failed to load citation excerpt",
          );
        }
      } finally {
        if (!cancelled) setExcerptLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [
    api,
    selectedDocId,
    pageNumber,
    selectedChunkId,
    fallbackQuote,
    documents,
  ]);

  useEffect(() => {
    if (!selectedDocId) return;
    const timer = window.setTimeout(() => {
      document
        .getElementById("citation-panel")
        ?.scrollIntoView({ behavior: "smooth", block: "start" });
    }, 50);
    return () => window.clearTimeout(timer);
  }, [selectedDocId, excerpt, excerptLoading]);

  function clearCitation() {
    router.replace("/documents");
  }

  async function handleDelete(doc: DocumentRecord) {
    const status = (doc.status || "").toLowerCase();
    const msg =
      status === "ready"
        ? `Delete “${doc.title}”? This removes the file and its indexed chunks.`
        : `Delete “${doc.title}”?`;
    if (!window.confirm(msg)) return;
    setBusyDocumentId(doc.id);
    setActionError(null);
    try {
      await api.deleteDocument(doc.id);
      if (selectedDocId === doc.id) clearCitation();
      await load();
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Failed to delete document",
      );
    } finally {
      setBusyDocumentId(null);
    }
  }

  async function handleReingest(doc: DocumentRecord) {
    setBusyDocumentId(doc.id);
    setActionError(null);
    try {
      await api.reingestDocument(doc.id);
      await load();
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Failed to re-ingest document",
      );
    } finally {
      setBusyDocumentId(null);
    }
  }

  const showCitation =
    Boolean(selectedDocId) &&
    (excerptLoading || excerptError || excerpt || fallbackQuote);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Documents"
        description="Upload operational files and track ingestion status for the current workspace. Research citations primarily open beside chat on the Dashboard."
      />

      {showCitation && (
        <CitationPanel
          documentTitle={excerpt?.document_title}
          pageNumber={excerpt?.page_number ?? pageNumber}
          sectionPath={excerpt?.section_path}
          content={excerpt?.content || fallbackQuote || ""}
          pageContent={excerpt?.page_content}
          loading={excerptLoading}
          error={excerptError}
          onClear={clearCitation}
        />
      )}

      <DocumentUploader onUploaded={load} />
      <SectionLabel
        aside={
          <button
            type="button"
            onClick={() => void load()}
            className="text-sm text-accent hover:underline"
          >
            Refresh
          </button>
        }
      >
        Ingestion status
      </SectionLabel>
      {actionError && (
        <p className="text-sm text-status-failed" role="alert">
          {actionError}
        </p>
      )}
      <DocumentsTable
        documents={documents}
        loading={loading}
        error={error}
        selectedDocumentId={selectedDocId}
        busyDocumentId={busyDocumentId}
        onDelete={handleDelete}
        onReingest={handleReingest}
      />
    </div>
  );
}

export default function DocumentsPage() {
  return (
    <Suspense
      fallback={
        <p className="text-sm text-ink-muted py-8 text-center">
          Loading documents…
        </p>
      }
    >
      <DocumentsPageInner />
    </Suspense>
  );
}
