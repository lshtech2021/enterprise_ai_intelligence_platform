"use client";

import { useEffect, useState } from "react";
import type { ResearchReport } from "@/lib/api";
import { ResearchReportView } from "@/components/ResearchReportView";

const REPORTS_KEY = "eaip.saved_reports";

export default function ReportsPage() {
  const [reports, setReports] = useState<ResearchReport[]>([]);

  useEffect(() => {
    try {
      const raw = localStorage.getItem(REPORTS_KEY);
      setReports(raw ? (JSON.parse(raw) as ResearchReport[]) : []);
    } catch {
      setReports([]);
    }
  }, []);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="font-serif text-2xl text-ink">Reports</h1>
        <p className="mt-1 text-sm text-ink-muted">
          Recent research reports from the Dashboard agent (stored locally for
          this browser).
        </p>
      </div>

      {reports.length === 0 ? (
        <div className="rounded border border-dashed border-border bg-surface-muted px-6 py-12 text-center">
          <p className="text-sm text-ink-muted">
            No saved reports yet. Run a question from the Dashboard to generate
            one.
          </p>
        </div>
      ) : (
        <div className="space-y-6">
          {reports.map((report) => (
            <div key={report.id ?? report.question}>
              {report.created_at && (
                <p className="mb-2 text-xs text-ink-subtle">
                  {new Date(report.created_at).toLocaleString()}
                </p>
              )}
              <ResearchReportView report={report} />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
