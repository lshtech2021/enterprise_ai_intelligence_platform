"use client";

import { useEffect, useState } from "react";
import { AskQuestionForm } from "@/components/AskQuestionForm";
import { SupersetEmbed } from "@/components/SupersetEmbed";
import { useAuth } from "@/components/DevAuthProvider";

const DEFAULT_DASHBOARD_ID =
  process.env.NEXT_PUBLIC_SUPERSET_DASHBOARD_ID ?? "eaip-ops-kpis";

export default function DashboardPage() {
  const { api } = useAuth();
  const [guestToken, setGuestToken] = useState<string | null>(null);
  const [embedError, setEmbedError] = useState<string | null>(null);
  const [metricsCount, setMetricsCount] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [session, metrics] = await Promise.all([
          api.mintEmbedToken(DEFAULT_DASHBOARD_ID),
          api.listMetrics().catch(() => []),
        ]);
        if (cancelled) return;
        setGuestToken(session.guest_token);
        setMetricsCount(Array.isArray(metrics) ? metrics.length : 0);
        setEmbedError(null);
      } catch (err) {
        if (cancelled) return;
        setEmbedError(
          err instanceof Error ? err.message : "Failed to mint embed token",
        );
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [api]);

  return (
    <div className="space-y-8">
      <div>
        <h1 className="font-serif text-2xl text-ink">Dashboard</h1>
        <p className="mt-1 text-sm text-ink-muted">
          Upload ops docs, review KPI embeds, then ask the agent for a cited
          root-cause report combining SQL metrics and document evidence.
        </p>
        {metricsCount !== null && (
          <p className="mt-1 text-xs text-ink-subtle">
            Semantic metrics available: {metricsCount}
          </p>
        )}
      </div>

      <section className="space-y-3">
        <h2 className="text-sm font-medium text-ink">Embedded analytics</h2>
        {embedError && (
          <p className="text-xs text-status-failed" role="alert">
            {embedError}
          </p>
        )}
        <SupersetEmbed
          guestToken={guestToken}
          dashboardId={DEFAULT_DASHBOARD_ID}
          supersetUrl={process.env.NEXT_PUBLIC_SUPERSET_URL}
        />
      </section>

      <section className="space-y-3">
        <h2 className="text-sm font-medium text-ink">Agent research</h2>
        <AskQuestionForm />
      </section>
    </div>
  );
}
