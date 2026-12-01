"use client";

import type { ReactNode } from "react";

type Props = {
  children: ReactNode;
  aside?: ReactNode;
};

export function SectionLabel({ children, aside }: Props) {
  return (
    <div className="flex items-center justify-between gap-3">
      <h2 className="text-xs font-semibold uppercase tracking-[0.08em] text-ink-subtle">
        {children}
      </h2>
      {aside}
    </div>
  );
}
