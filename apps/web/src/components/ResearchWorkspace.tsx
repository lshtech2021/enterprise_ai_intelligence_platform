"use client";

import { useState, type FormEvent } from "react";
import { useAuth } from "./DevAuthProvider";
import { DocumentPreviewPane } from "./DocumentPreviewPane";
import { ResearchReportView } from "./ResearchReportView";
import { SectionLabel } from "./SectionLabel";
import type { ResearchReport, SelectedCitation } from "@/lib/api";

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

export function ResearchWorkspace() {
  const { api } = useAuth();
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<ResearchReport | null>(null);
  const [selected, setSelected] = useState<SelectedCitation | null>(null);
  const [jumpToken, setJumpToken] = useState(0);
  const [mobileShowPreview, setMobileShowPreview] = useState(false);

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
    setSelected(null);
    setJumpToken(0);
    setMobileShowPreview(false);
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

  function selectCitation(citation: SelectedCitation) {
    setSelected(citation);
    setJumpToken((n) => n + 1);
    setMobileShowPreview(true);
  }

  function clearCitation() {
    setSelected(null);
    setJumpToken(0);
    setMobileShowPreview(false);
  }

  return (
    <div className="space-y-3">
      <SectionLabel>Agent research</SectionLabel>

      <div className="grid gap-4 lg:grid-cols-2 lg:items-stretch">
        {/* Left: ask + report */}
        <div
          className={`min-w-0 space-y-4 ${
            mobileShowPreview && selected ? "hidden lg:block" : "block"
          }`}
        >
          <form
            onSubmit={onSubmit}
            className="space-y-3 rounded-lg border border-border bg-surface-raised p-4 shadow-sm"
          >
            <label
              htmlFor="ask-q"
              className="block text-sm font-medium text-ink"
            >
              Ask a root-cause question
            </label>
            <textarea
              id="ask-q"
              rows={3}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="e.g. Why did warehouse fill rate drop in Q3?"
              className="w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-ink placeholder:text-ink-subtle focus:outline-none focus:ring-2 focus:ring-accent/40"
            />
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="submit"
                disabled={busy}
                className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent-hover disabled:opacity-60"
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

          {report && (
            <ResearchReportView
              report={report}
              linkToDocuments={false}
              onSelectCitation={selectCitation}
              selectedCitation={selected}
            />
          )}
        </div>

        {/* Right: preview */}
        <div
          className={`min-h-[320px] lg:min-h-[560px] ${
            mobileShowPreview && selected ? "block" : "hidden lg:block"
          }`}
        >
          <DocumentPreviewPane
            citation={selected}
            onClear={clearCitation}
            showBack={Boolean(selected)}
            jumpToken={jumpToken}
          />
        </div>
      </div>
    </div>
  );
}
