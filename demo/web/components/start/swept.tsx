"use client";

import { type ReactNode, useRef } from "react";
import { useAway } from "@/lib/use-away";

/** Its content, and a light that runs over it now and then. It hides what is beyond its edges. */
export function Swept({ children, className }: { children: ReactNode; className: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useAway(ref);
  return (
    <div ref={ref} aria-hidden="true" className={`relative overflow-hidden ${className}`}>
      {children}
      <span className="sweep" />
    </div>
  );
}
