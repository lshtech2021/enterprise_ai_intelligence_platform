"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  MOCK_WORKSPACES,
  defaultDevIdentity,
  isDevAuthEnabled,
  keycloakClientId,
  keycloakIssuer,
  type DevAuthIdentity,
  type Workspace,
} from "@/lib/auth";
import { createApiClient, type ApiClient } from "@/lib/api";
import {
  clearOidcSession,
  loadOidcSession,
  pkceChallenge,
  randomString,
  savePkceState,
  type OidcSession,
} from "@/lib/oidc";

type AuthContextValue = {
  enabled: boolean;
  mode: "dev" | "oidc" | "anonymous";
  identity: DevAuthIdentity;
  workspaces: Workspace[];
  setWorkspaceId: (id: string) => void;
  api: ApiClient;
  login: () => Promise<void>;
  logout: () => void;
  bearerToken: string | null;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function DevAuthProvider({ children }: { children: ReactNode }) {
  const devEnabled = isDevAuthEnabled();
  const [workspaceId, setWorkspaceIdState] = useState(
    () => MOCK_WORKSPACES[0].id,
  );
  const [oidc, setOidc] = useState<OidcSession | null>(null);
  const [apiWorkspaces, setApiWorkspaces] = useState<Workspace[]>([]);

  useEffect(() => {
    if (!devEnabled) {
      setOidc(loadOidcSession());
    }
  }, [devEnabled]);

  const identity = useMemo(() => {
    if (devEnabled) return defaultDevIdentity(workspaceId);
    return {
      tenantId: oidc?.tenantId || "",
      workspaceId: oidc?.workspaceId || workspaceId,
      userId: oidc?.userId || "anonymous",
      principals: oidc?.userId ? [`user:${oidc.userId}`] : [],
    };
  }, [devEnabled, workspaceId, oidc]);

  const setWorkspaceId = useCallback((id: string) => {
    setWorkspaceIdState(id);
  }, []);

  const bearerToken = !devEnabled && oidc?.accessToken ? oidc.accessToken : null;

  const api = useMemo(
    () =>
      createApiClient({
        identity: devEnabled ? identity : null,
        bearerToken,
        workspaceIdOverride: workspaceId,
      }),
    [devEnabled, identity, bearerToken, workspaceId],
  );

  useEffect(() => {
    if (devEnabled) {
      setApiWorkspaces(MOCK_WORKSPACES);
      return;
    }
    if (!bearerToken) {
      setApiWorkspaces([]);
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const rows = await api.listWorkspaces();
        if (cancelled) return;
        const mapped = rows.map((w) => ({ id: w.id, name: w.name }));
        setApiWorkspaces(mapped);
        if (mapped.length && !mapped.some((w) => w.id === workspaceId)) {
          setWorkspaceIdState(mapped[0].id);
        }
      } catch {
        if (!cancelled) setApiWorkspaces([]);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [api, bearerToken, devEnabled, workspaceId]);

  const login = useCallback(async () => {
    const verifier = randomString(32);
    const challenge = await pkceChallenge(verifier);
    const state = randomString(16);
    savePkceState(state, verifier);
    const issuer = keycloakIssuer();
    const redirectUri = `${window.location.origin}/auth/callback`;
    const url = new URL(`${issuer}/protocol/openid-connect/auth`);
    url.searchParams.set("client_id", keycloakClientId());
    url.searchParams.set("redirect_uri", redirectUri);
    url.searchParams.set("response_type", "code");
    url.searchParams.set("scope", "openid profile email");
    url.searchParams.set("state", state);
    url.searchParams.set("code_challenge", challenge);
    url.searchParams.set("code_challenge_method", "S256");
    window.location.href = url.toString();
  }, []);

  const logout = useCallback(() => {
    clearOidcSession();
    setOidc(null);
    if (!devEnabled) {
      const issuer = keycloakIssuer();
      const redirect = encodeURIComponent(window.location.origin + "/documents");
      window.location.href = `${issuer}/protocol/openid-connect/logout?client_id=${encodeURIComponent(keycloakClientId())}&post_logout_redirect_uri=${redirect}`;
    }
  }, [devEnabled]);

  const mode: AuthContextValue["mode"] = devEnabled
    ? "dev"
    : bearerToken
      ? "oidc"
      : "anonymous";

  const value = useMemo(
    () => ({
      enabled: mode !== "anonymous",
      mode,
      identity,
      workspaces: apiWorkspaces.length ? apiWorkspaces : MOCK_WORKSPACES,
      setWorkspaceId,
      api,
      login,
      logout,
      bearerToken,
    }),
    [
      mode,
      identity,
      apiWorkspaces,
      setWorkspaceId,
      api,
      login,
      logout,
      bearerToken,
    ],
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
