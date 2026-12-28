"use client";

import { animate } from "motion";
import { useEffect, useRef } from "react";
import { formatTokens } from "@/lib/format";

/**
 * Counts down from one number to another, once. The page is delivered with the final number, so
 * it is right without JavaScript, and for visitors who asked their system for less motion.
 */
export function TokenCounter({ from, to, delay }: { from: number; to: number; delay: number }) {
  const ref = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const show = (n: number) => {
      if (ref.current) ref.current.textContent = formatTokens(n);
    };
    show(from);
    const running = animate(from, to, { duration: 1.2, delay, ease: "easeInOut", onUpdate: show });
    return () => {
      running.stop();
      show(to);
    };
  }, [from, to, delay]);

  return (
    <span ref={ref} aria-hidden="true">
      {formatTokens(to)}
    </span>
  );
}
