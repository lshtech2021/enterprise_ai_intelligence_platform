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
  const { enabled, identity } = useAuth();

  return (
    <div className="min-h-screen flex flex-col">
      <header className="border-b border-border bg-surface-raised">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <div className="flex h-14 items-center justify-between gap-4">
            <div className="flex items-center gap-8">
              <Link
                href="/documents"
                className="font-serif text-lg tracking-tight text-ink"
              >
                EAIP
              </Link>
              <nav className="hidden sm:flex items-center gap-1" aria-label="Main">
                {NAV.map((item) => {
                  const active = pathname.startsWith(item.href);
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      className={`rounded px-3 py-1.5 text-sm transition-colors ${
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
            <div className="flex items-center gap-3">
              {enabled && (
                <span
                  className="hidden md:inline text-xs text-ink-subtle"
                  title={`User ${identity.userId}`}
                >
                  Dev auth
                </span>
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
                  className={`rounded px-3 py-1 text-sm whitespace-nowrap ${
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
      <main className="flex-1 mx-auto w-full max-w-6xl px-4 sm:px-6 py-8">
        {children}
      </main>
    </div>
  );
}
