"use client";

import { useAuth } from "./DevAuthProvider";

export function WorkspaceSwitcher() {
  const { identity, workspaces, setWorkspaceId } = useAuth();

  return (
    <label className="flex items-center gap-2 text-sm">
      <span className="sr-only">Workspace</span>
      <select
        className="rounded border border-border bg-surface px-2.5 py-1.5 text-sm text-ink focus:outline-none focus:ring-2 focus:ring-accent/40"
        value={identity.workspaceId}
        onChange={(e) => setWorkspaceId(e.target.value)}
        aria-label="Switch workspace"
      >
        {workspaces.map((ws) => (
          <option key={ws.id} value={ws.id}>
            {ws.name}
          </option>
        ))}
      </select>
    </label>
  );
}
