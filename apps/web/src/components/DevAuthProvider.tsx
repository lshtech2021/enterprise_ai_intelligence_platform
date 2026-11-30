"use client";

import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  MOCK_WORKSPACES,
  defaultDevIdentity,
  isDevAuthEnabled,
  type DevAuthIdentity,
  type Workspace,
} from "@/lib/auth";
import { createApiClient, type ApiClient } from "@/lib/api";

type AuthContextValue = {
  enabled: boolean;
  identity: DevAuthIdentity;
  workspaces: Workspace[];
  setWorkspaceId: (id: string) => void;
  api: ApiClient;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function DevAuthProvider({ children }: { children: ReactNode }) {
  const enabled = isDevAuthEnabled();
  const [workspaceId, setWorkspaceIdState] = useState(
    () => MOCK_WORKSPACES[0].id,
  );

  const identity = useMemo(
    () => defaultDevIdentity(workspaceId),
    [workspaceId],
  );

  const setWorkspaceId = useCallback((id: string) => {
    setWorkspaceIdState(id);
  }, []);

  const api = useMemo(
    () => createApiClient({ identity: enabled ? identity : null }),
    [enabled, identity],
  );

  const value = useMemo(
    () => ({
      enabled,
      identity,
      workspaces: MOCK_WORKSPACES,
      setWorkspaceId,
      api,
    }),
    [enabled, identity, setWorkspaceId, api],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within DevAuthProvider");
  }
  return ctx;
}
