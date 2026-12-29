"use client";

import { type CSSProperties, type ReactNode, useEffect, useRef } from "react";

interface RevealProps {
  children: ReactNode;
  as?: "div" | "li" | "p" | "h1" | "h2" | "ul";
  /** Milliseconds to wait, so that neighbours come one after the other. */
  delay?: number;
  /** Stays visible itself, and only tells its children (`word`, `fill-in`, `pop`) to begin. */
  stage?: boolean;
  className?: string;
  id?: string;
}

/**
 * Brings its content in when it is scrolled to: it rises, fades in and gets sharp, once. The look
 * is in globals.css. It hides nothing without JavaScript or for visitors who want less motion.
 */
export function Reveal({
  children,
  as: Tag = "div",
  delay = 0,
  stage = false,
  className = "",
  id,
}: RevealProps) {
  const ref = useRef<HTMLElement>(null);

  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    // An attribute and not React state: nothing has to be drawn again for it.
    const seen = new IntersectionObserver(
      (entries) => {
        if (!entries.some((entry) => entry.isIntersecting)) return;
        element.setAttribute("data-shown", "");
        seen.disconnect();
      },
      // No limit at the top: after a jump to the end, everything above counts as seen.
      { rootMargin: "1000000px 0px -9% 0px" },
    );
    seen.observe(element);
    return () => seen.disconnect();
  }, []);

  return (
    <Tag
      // One ref for several kinds of elements; all of them are HTMLElements.
      ref={ref as never}
      id={id}
      className={`${stage ? "stage" : "reveal"} ${className}`}
      style={delay ? ({ "--delay": `${delay}ms` } as CSSProperties) : undefined}
    >
      {children}
    </Tag>
  );
}

/** The words of a headline, which come in one by one. Use it inside of `Reveal`. */
export function Words({ children, from = 0 }: { children: string; from?: number }) {
  return children.split(" ").map((word, i) => (
    <span key={i}>
      {i > 0 && " "}
      <span className="word" style={{ "--i": from + i } as CSSProperties}>
        {word}
      </span>
    </span>
  ));
}
