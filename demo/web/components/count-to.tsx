"use client";

import { useEffect, useRef } from "react";
import { formatPercent, formatTokens } from "@/lib/format";

const FORMATS = { tokens: formatTokens, percent: formatPercent };
const MS = 1500;

interface Props {
  value: number;
  as: keyof typeof FORMATS;
  /** Where it starts to count. */
  from?: number;
}

/** A number that counts up once when it is seen. The page always arrives with the final number. */
export function CountTo({ value, as, from = 0 }: Props) {
  const ref = useRef<HTMLSpanElement>(null);
  const text = FORMATS[as](value);

  useEffect(() => {
    const element = ref.current;
    if (!element || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let frame = 0;
    const seen = new IntersectionObserver((entries) => {
      if (!entries.some((entry) => entry.isIntersecting)) return;
      seen.disconnect();
      const begin = performance.now();
      const tick = (now: number) => {
        const t = Math.min(Math.max((now - begin) / MS, 0), 1);
        const eased = 1 - (1 - t) ** 4;
        element.textContent = t === 1 ? text : FORMATS[as](from + (value - from) * eased);
        if (t < 1) frame = requestAnimationFrame(tick);
      };
      frame = requestAnimationFrame(tick);
    });
    seen.observe(element);
    return () => {
      seen.disconnect();
      cancelAnimationFrame(frame);
      element.textContent = text;
    };
  }, [value, as, from, text]);

  return <span ref={ref}>{text}</span>;
}
