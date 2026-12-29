"use client";

import { type ReactNode, useEffect, useRef } from "react";
import { isQuiet, strike } from "@/lib/forge";

/** The half of the headline that comes down like a hammer. Sparks fly from both of its ends. */
export function Slam({ children, className = "" }: { children: ReactNode; className?: string }) {
  const ref = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const element = ref.current;
    if (!element || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let gone = false;
    const hit = () => {
      if (gone || isQuiet()) return;
      const { left, top, width, height } = element.getBoundingClientRect();
      const text = Math.min(element.firstElementChild?.getBoundingClientRect().width ?? 0, width);
      strike({ x: left + width / 2, y: top + height * 0.7, power: 1, width: text + 12 });
    };
    // The fall is a CSS animation, which began before React did. The blow is its end.
    const fall = element
      .getAnimations()
      .find((a) => a instanceof CSSAnimation && a.animationName === "slam");
    void fall?.finished.then(hit, () => {});
    return () => {
      gone = true;
    };
  }, []);

  return (
    <span ref={ref} className={`slam ${className}`}>
      {children}
    </span>
  );
}
