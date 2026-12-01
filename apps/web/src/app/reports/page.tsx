"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import type { ResearchReport } from "@/lib/api";
import { PageHeader } from "@/components/PageHeader";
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
    <div className="space-y-6">
      <PageHeader
        title="Reports"
        description="Recent research reports from the Dashboard agent (stored locally in this browser)."
      />

      {reports.length === 0 ? (
        <div className="rounded-lg border border-dashed border-border bg-surface-raised/60 px-6 py-14 text-center">
          <p className="text-sm text-ink-muted">
            No saved reports yet.{" "}
            <Link href="/dashboard" className="text-accent hover:underline">
              Ask a question on the Dashboard
            </Link>{" "}
            to generate one.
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
