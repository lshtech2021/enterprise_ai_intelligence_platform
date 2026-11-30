"use client";

import { useState, type FormEvent } from "react";
import { useAuth } from "./DevAuthProvider";
import type { ResearchReport } from "@/lib/api";
import { ResearchReportView } from "./ResearchReportView";

const REPORTS_KEY = "eaip.saved_reports";

function persistReport(report: ResearchReport) {
  try {
    const raw = localStorage.getItem(REPORTS_KEY);
    const prev: ResearchReport[] = raw ? JSON.parse(raw) : [];
    const next = [
      { ...report, created_at: new Date().toISOString() },
      ...prev.filter((r) => r.id !== report.id),
    ].slice(0, 20);
    localStorage.setItem(REPORTS_KEY, JSON.stringify(next));
  } catch {
    /* ignore storage errors */
  }
}

export function AskQuestionForm() {
  const { api } = useAuth();
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<ResearchReport | null>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const q = question.trim();
    if (!q) {
      setError("Enter a question.");
      return;
    }
    setBusy(true);
    setError(null);
    setReport(null);
    try {
      const result = await api.research(q);
      setReport(result);
      persistReport(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Research request failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <form onSubmit={onSubmit} className="space-y-3">
        <label htmlFor="ask-q" className="block text-sm font-medium text-ink">
          Ask a root-cause question
        </label>
        <textarea
          id="ask-q"
          rows={3}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="e.g. Why did warehouse fill rate drop in Q3?"
          className="w-full rounded border border-border bg-surface-raised px-3 py-2 text-sm text-ink placeholder:text-ink-subtle focus:outline-none focus:ring-2 focus:ring-accent/40"
        />
        <div className="flex items-center gap-3">
          <button
            type="submit"
            disabled={busy}
            className="rounded bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent-hover disabled:opacity-60"
          >
            {busy ? "Researching…" : "Ask agent"}
          </button>
          {error && (
            <p className="text-sm text-status-failed" role="alert">
              {error}
            </p>
          )}
        </div>
      </form>
      {report && <ResearchReportView report={report} />}
    </div>
  );
}
