/**
 * Auth helpers for EAIP web.
 * Dev mode uses bearer-less identity headers instead of Keycloak.
 */

export type Workspace = {
  id: string;
  name: string;
};

export type DevAuthIdentity = {
  tenantId: string;
  workspaceId: string;
  userId: string;
  principals: string[];
};

export const MOCK_WORKSPACES: Workspace[] = [
  { id: "00000000-0000-4000-8000-0000000000a1", name: "Operations" },
  { id: "00000000-0000-4000-8000-0000000000a2", name: "Finance" },
];

export function isDevAuthEnabled(): boolean {
  const flag = process.env.NEXT_PUBLIC_DEV_AUTH;
  // Default true for local when unset
  return flag === undefined || flag === "" || flag === "1" || flag === "true";
}

export function defaultDevIdentity(workspaceId?: string): DevAuthIdentity {
  const principalsRaw =
    process.env.NEXT_PUBLIC_DEV_PRINCIPALS ?? "workspace:ops,group:analysts";
  return {
    tenantId:
      process.env.NEXT_PUBLIC_DEV_TENANT_ID ??
      "00000000-0000-4000-8000-000000000001",
    workspaceId: workspaceId ?? MOCK_WORKSPACES[0].id,
    userId: process.env.NEXT_PUBLIC_DEV_USER_ID ?? "dev-user",
    principals: principalsRaw
      .split(",")
      .map((p) => p.trim())
      .filter(Boolean),
  };
}

/** Headers sent when DevAuth is active (no Authorization bearer). */
export function buildDevAuthHeaders(identity: DevAuthIdentity): HeadersInit {
  return {
    "X-Tenant-Id": identity.tenantId,
    "X-Workspace-Id": identity.workspaceId,
    "X-User-Id": identity.userId,
    "X-Principals": identity.principals.join(","),
  };
}
