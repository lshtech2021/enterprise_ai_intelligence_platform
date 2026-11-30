"use client";

type Props = {
  guestToken?: string | null;
  dashboardId?: string | null;
  supersetUrl?: string | null;
};

/**
 * Placeholder for an embedded Apache Superset dashboard.
 * When guestToken + dashboardId + supersetUrl are present, renders an iframe;
 * otherwise shows a scaffold panel for SLICE-01.
 */
export function SupersetEmbed({
  guestToken,
  dashboardId,
  supersetUrl,
}: Props) {
  const base = (supersetUrl ?? process.env.NEXT_PUBLIC_SUPERSET_URL ?? "").replace(
    /\/$/,
    "",
  );
  const id =
    dashboardId ?? process.env.NEXT_PUBLIC_SUPERSET_DASHBOARD_ID ?? "";

  const canEmbed = Boolean(base && id && guestToken);

  if (!canEmbed) {
    return (
      <div className="flex min-h-[280px] flex-col items-center justify-center gap-2 rounded border border-dashed border-border bg-surface-muted px-6 text-center">
        <p className="font-serif text-lg text-ink">Superset dashboard</p>
        <p className="max-w-md text-sm text-ink-muted">
          Embed placeholder — provide{" "}
          <code className="text-xs text-ink">guestToken</code>,{" "}
          <code className="text-xs text-ink">dashboardId</code>, and{" "}
          <code className="text-xs text-ink">supersetUrl</code> to load the KPI
          view.
        </p>
        <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-left text-xs text-ink-subtle">
          <dt>URL</dt>
          <dd>{base || "—"}</dd>
          <dt>Dashboard</dt>
          <dd>{id || "—"}</dd>
          <dt>Token</dt>
          <dd>{guestToken ? "set" : "missing"}</dd>
        </dl>
      </div>
    );
  }

  const src = `${base}/embedded/${encodeURIComponent(id)}?standalone=1&guest_token=${encodeURIComponent(guestToken!)}`;

  return (
    <iframe
      title="Superset dashboard"
      src={src}
      className="h-[420px] w-full rounded border border-border bg-white"
      allow="fullscreen"
    />
  );
}
