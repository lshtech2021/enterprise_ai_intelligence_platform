/** Browser-side PKCE helpers for Keycloak authorization code flow. */

function base64Url(bytes: Uint8Array): string {
  let binary = "";
  bytes.forEach((b) => {
    binary += String.fromCharCode(b);
  });
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function randomString(byteLength = 32): string {
  const bytes = new Uint8Array(byteLength);
  crypto.getRandomValues(bytes);
  return base64Url(bytes);
}

export async function pkceChallenge(verifier: string): Promise<string> {
  const data = new TextEncoder().encode(verifier);
  const digest = await crypto.subtle.digest("SHA-256", data);
  return base64Url(new Uint8Array(digest));
}

export type OidcSession = {
  accessToken: string;
  refreshToken?: string;
  idToken?: string;
  expiresAt: number;
  tenantId?: string;
  workspaceId?: string;
  userId?: string;
};

const SESSION_KEY = "eaip.oidc.session";
const PKCE_KEY = "eaip.oidc.pkce";

export function savePkceState(state: string, verifier: string): void {
  sessionStorage.setItem(PKCE_KEY, JSON.stringify({ state, verifier }));
}

export function loadPkceState(): { state: string; verifier: string } | null {
  try {
    const raw = sessionStorage.getItem(PKCE_KEY);
    return raw ? (JSON.parse(raw) as { state: string; verifier: string }) : null;
  } catch {
    return null;
  }
}

export function clearPkceState(): void {
  sessionStorage.removeItem(PKCE_KEY);
}

export function saveOidcSession(session: OidcSession): void {
  sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
}

export function loadOidcSession(): OidcSession | null {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const session = JSON.parse(raw) as OidcSession;
    if (session.expiresAt && Date.now() > session.expiresAt - 15_000) {
      return null;
    }
    return session;
  } catch {
    return null;
  }
}

export function clearOidcSession(): void {
  sessionStorage.removeItem(SESSION_KEY);
}

export function decodeJwtPayload(token: string): Record<string, unknown> {
  const part = token.split(".")[1];
  if (!part) return {};
  const json = atob(part.replace(/-/g, "+").replace(/_/g, "/"));
  return JSON.parse(json) as Record<string, unknown>;
}
