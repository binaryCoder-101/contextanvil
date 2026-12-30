"use client";

import { type AnimationEvent, type ReactNode, useEffect, useRef } from "react";
import { isQuiet, strike } from "@/lib/forge";
import { useAway } from "@/lib/use-away";

/** The half of the headline that comes down like a hammer. Sparks fly from both of its ends. */
export function Slam({ children, className = "" }: { children: ReactNode; className?: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  useAway(ref);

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

  /** The light has run over the metal. Sets the next one off, which waits a while first. */
  const again = ({ animationName, currentTarget }: AnimationEvent<HTMLSpanElement>) => {
    if (!animationName.startsWith("shine")) return;
    // Without pauses between them, as this setting has it, they would follow each other nonstop.
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    currentTarget.dataset.turn = currentTarget.dataset.turn === "odd" ? "even" : "odd";
  };

  return (
    <span ref={ref} onAnimationEnd={again} className={`slam ${className}`}>
      {children}
    </span>
  );
}
