"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import type { ResearchReport } from "@/lib/api";
import { useAuth } from "@/components/DevAuthProvider";
import { PageHeader } from "@/components/PageHeader";
import { ResearchReportView } from "@/components/ResearchReportView";

export default function ReportsPage() {
  const { api } = useAuth();
  const [reports, setReports] = useState<ResearchReport[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const rows = await api.listReports();
        if (!cancelled) setReports(rows);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load reports");
          setReports([]);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [api]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports"
        description="Research reports for this workspace, stored in PostgreSQL (and optionally SeaweedFS)."
      />

      {loading && (
        <p className="text-sm text-ink-muted">Loading reports…</p>
      )}
      {error && (
        <p className="text-sm text-status-failed" role="alert">
          {error}
        </p>
      )}

      {!loading && !error && reports.length === 0 ? (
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
