"use client";

import { useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { ResearchWorkspace } from "@/components/ResearchWorkspace";
import { SectionLabel } from "@/components/SectionLabel";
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
      <PageHeader
        title="Dashboard"
        description="Review KPI embeds, then ask the agent for a cited root-cause report. Citations open the source document beside the chat."
        meta={
          metricsCount !== null
            ? `Semantic metrics available: ${metricsCount}`
            : undefined
        }
      />

      <section className="space-y-3">
        <SectionLabel>Embedded analytics</SectionLabel>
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

      <ResearchWorkspace />
    </div>
  );
}
