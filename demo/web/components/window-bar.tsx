"use client";

import { type ReactNode, useRef } from "react";
import { useAway } from "@/lib/use-away";

interface WindowBarProps {
  /** Shown in code type, like the name of a file. */
  title: string;
  /** A few words after the title. */
  note?: string;
  /** A small tag at the right end, such as "real run". */
  badge?: ReactNode;
  className?: string;
}

/** The top of a window: three lights, a title and a tag. Pure decoration around a demo. */
export function WindowBar({ title, note, badge, className = "" }: WindowBarProps) {
  return (
    <div
      className={`window-bar flex min-w-0 items-center gap-3 px-4 py-2.5 font-mono text-xs text-muted-foreground ${className}`}
    >
      <span aria-hidden="true" className="flex shrink-0 gap-1.5">
        <span className="size-2.5 rounded-full bg-[#ff5f57]/85" />
        <span className="size-2.5 rounded-full bg-[#febc2e]/85" />
        <span className="size-2.5 rounded-full bg-[#28c840]/85" />
      </span>
      <span className="truncate">
        <span className="text-foreground/85">{title}</span>
        {note && <span className="max-sm:hidden"> — {note}</span>}
      </span>
      {badge && (
        <span className="ml-auto flex shrink-0 items-center gap-1.5 rounded-full border px-2 py-0.5 text-[0.65rem] tracking-wider uppercase">
          <span aria-hidden="true" className="ping size-1.5 rounded-full bg-hot" />
          {badge}
        </span>
      )}
    </div>
  );
}

interface FrameProps extends WindowBarProps {
  children: ReactNode;
  /** How it tilts into place: when the page opens, or while it is scrolled to. */
  tilt?: "load" | "scroll";
}

/** A demo panel (an element with the `surface` class) under a window bar. */
export function Frame({ children, tilt = "scroll", ...bar }: FrameProps) {
  const ref = useRef<HTMLDivElement>(null);
  useAway(ref);
  return (
    <div ref={ref} className={`frame tilt-${tilt}`}>
      <span aria-hidden="true" className="frame-light" />
      <WindowBar
        {...bar}
        className="rounded-t-[1.125rem] border bg-card shadow-[inset_0_1px_0_var(--rim)]"
      />
      {children}
    </div>
  );
}
