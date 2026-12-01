"use client";

import { useRef, useState, type FormEvent } from "react";
import { useAuth } from "./DevAuthProvider";

type Props = {
  onUploaded?: () => void;
};

export function DocumentUploader({ onUploaded }: Props) {
  const { api } = useAuth();
  const inputRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const file = inputRef.current?.files?.[0];
    if (!file) {
      setError("Choose a file to upload.");
      return;
    }
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await api.uploadDocument(file, file.name);
      setMessage(`Uploaded “${file.name}”.`);
      if (inputRef.current) inputRef.current.value = "";
      onUploaded?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      onSubmit={onSubmit}
      className="space-y-3 rounded border border-border bg-surface-raised p-4"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <div className="min-w-0 flex-1">
          <label
            htmlFor="doc-file"
            className="mb-1.5 block text-sm font-medium text-ink"
          >
            Upload document
          </label>
          <input
            id="doc-file"
            ref={inputRef}
            type="file"
            accept=".pdf,.doc,.docx,.html,.htm,.xlsx,.xls,.pptx,.txt,.md,.png,.jpg,.jpeg"
            className="block w-full text-sm text-ink-muted file:mr-3 file:rounded file:border-0 file:bg-accent file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-white hover:file:bg-accent-hover"
          />
        </div>
        <button
          type="submit"
          disabled={busy}
          className="shrink-0 rounded bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent-hover disabled:opacity-60"
        >
          {busy ? "Uploading…" : "Upload"}
        </button>
      </div>
      {error && (
        <p className="text-sm text-status-failed" role="alert">
          {error}
        </p>
      )}
      {message && !error && (
        <p className="text-sm text-status-ready" role="status">
          {message}
        </p>
      )}
    </form>
  );
}
