"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  clearPkceState,
  decodeJwtPayload,
  loadPkceState,
  saveOidcSession,
} from "@/lib/oidc";
import { keycloakClientId, keycloakIssuer } from "@/lib/auth";

function AuthCallbackInner() {
  const router = useRouter();
  const params = useSearchParams();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const run = async () => {
      const code = params.get("code");
      const state = params.get("state");
      const err = params.get("error");
      if (err) {
        setError(params.get("error_description") || err);
        return;
      }
      const pkce = loadPkceState();
      if (!code || !state || !pkce || pkce.state !== state) {
        setError("Invalid OIDC callback state");
        return;
      }
      clearPkceState();
      const issuer = keycloakIssuer();
      const tokenUrl = `${issuer}/protocol/openid-connect/token`;
      const redirectUri = `${window.location.origin}/auth/callback`;
      const body = new URLSearchParams({
        grant_type: "authorization_code",
        client_id: keycloakClientId(),
        code,
        redirect_uri: redirectUri,
        code_verifier: pkce.verifier,
      });
      const res = await fetch(tokenUrl, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body,
      });
      if (!res.ok) {
        setError(`Token exchange failed (${res.status})`);
        return;
      }
      const data = (await res.json()) as {
        access_token: string;
        refresh_token?: string;
        id_token?: string;
        expires_in?: number;
      };
      const claims = decodeJwtPayload(data.access_token);
      saveOidcSession({
        accessToken: data.access_token,
        refreshToken: data.refresh_token,
        idToken: data.id_token,
        expiresAt: Date.now() + (data.expires_in ?? 300) * 1000,
        tenantId: String(claims.tenant_id ?? ""),
        workspaceId: String(claims.workspace_id ?? ""),
        userId: String(claims.preferred_username ?? claims.sub ?? ""),
      });
      router.replace("/documents");
    };
    void run();
  }, [params, router]);

  return (
    <div className="flex min-h-[40vh] items-center justify-center px-4">
      <p className="text-sm text-ink-muted">
        {error ? `Sign-in failed: ${error}` : "Completing Keycloak sign-in…"}
      </p>
    </div>
  );
}

export default function AuthCallbackPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-[40vh] items-center justify-center text-sm text-ink-muted">
          Completing Keycloak sign-in…
        </div>
      }
    >
      <AuthCallbackInner />
    </Suspense>
  );
}
