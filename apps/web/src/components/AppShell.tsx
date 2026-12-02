"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { WorkspaceSwitcher } from "./WorkspaceSwitcher";
import { useAuth } from "./DevAuthProvider";

const NAV = [
  { href: "/documents", label: "Documents" },
  { href: "/dashboard", label: "Dashboard" },
  { href: "/reports", label: "Reports" },
] as const;

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { mode, identity, login, logout } = useAuth();
  const wide = pathname.startsWith("/dashboard");

  return (
    <div className="min-h-screen flex flex-col">
      <header className="sticky top-0 z-30 border-b border-border/80 bg-surface-raised/90 backdrop-blur-md">
        <div
          className={`mx-auto w-full px-4 sm:px-6 ${wide ? "max-w-7xl" : "max-w-6xl"}`}
        >
          <div className="flex h-14 items-center justify-between gap-4">
            <div className="flex items-center gap-8 min-w-0">
              <Link
                href="/documents"
                className="font-serif text-lg tracking-tight text-ink shrink-0"
              >
                EAIP
              </Link>
              <nav
                className="hidden sm:flex items-center gap-1"
                aria-label="Main"
              >
                {NAV.map((item) => {
                  const active = pathname.startsWith(item.href);
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      className={`rounded-md px-3 py-1.5 text-sm transition-colors ${
                        active
                          ? "bg-accent-muted text-accent font-medium"
                          : "text-ink-muted hover:text-ink hover:bg-surface-muted"
                      }`}
                    >
                      {item.label}
                    </Link>
                  );
                })}
              </nav>
            </div>
            <div className="flex items-center gap-3 shrink-0">
              {mode === "dev" && (
                <span
                  className="hidden md:inline rounded-full bg-surface-muted px-2 py-0.5 text-[11px] uppercase tracking-wide text-ink-subtle"
                  title={`User ${identity.userId}`}
                >
                  Dev auth
                </span>
              )}
              {mode === "anonymous" && (
                <button
                  type="button"
                  onClick={() => void login()}
                  className="rounded-md bg-accent px-3 py-1.5 text-sm font-medium text-white hover:opacity-90"
                >
                  Sign in
                </button>
              )}
              {mode === "oidc" && (
                <button
                  type="button"
                  onClick={logout}
                  className="rounded-md px-2 py-1 text-xs text-ink-muted hover:bg-surface-muted hover:text-ink"
                >
                  Sign out
                </button>
              )}
              <WorkspaceSwitcher />
            </div>
          </div>
          <nav
            className="sm:hidden flex gap-1 pb-2 -mt-1 overflow-x-auto"
            aria-label="Main mobile"
          >
            {NAV.map((item) => {
              const active = pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`rounded-md px-3 py-1 text-sm whitespace-nowrap ${
                    active
                      ? "bg-accent-muted text-accent font-medium"
                      : "text-ink-muted"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>
      </header>
      <main
        className={`flex-1 mx-auto w-full px-4 sm:px-6 py-8 ${
          wide ? "max-w-7xl" : "max-w-6xl"
        }`}
      >
        {children}
      </main>
    </div>
  );
}
