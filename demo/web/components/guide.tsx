"use client";

import { type ReactNode, useEffect, useRef } from "react";
import { strike } from "@/lib/forge";
import { follow } from "@/lib/guide";

/** How far down the window the spark is, when it has caught up with the page. */
const LEVEL = 0.55;
/** From this far behind on, its tail has its full length. In pixels. */
const FAR = 260;

interface GuideProps {
  /** How wide the content is that the lines stand beside. */
  size?: "narrow" | "normal" | "wide";
  /** Whether there is a `data-guide-end` in the content. The lines stop there. */
  ends?: boolean;
  children: ReactNode;
}

/**
 * Two thin lines beside the content, from top to bottom. While the page is scrolled, a spark runs
 * down the left one and lights up each `GuideMark` that it passes. If there is a `data-guide-end` in
 * the content, the spark hits it like a hammer.
 *
 * The spark is moved frame by frame, but only until it has caught up. On a narrow window there is no
 * room for the lines, and they are not there.
 */
export function Guide({ size = "normal", ends = false, children }: GuideProps) {
  const area = useRef<HTMLDivElement>(null);
  const line = useRef<HTMLDivElement>(null);
  const spark = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const [box, done, ember] = [area.current, line.current, spark.current];
    const tail = ember?.querySelector("i");
    if (!box || !done || !ember || !tail) return;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    let marks: { element: Element; y: number }[] = [];
    let [top, end, height, hit, shown] = [0, 0, 1, false, false];
    let [y, last, frame, side] = [0, 0, 0, 1];
    // Where the spark should be, on the page.
    let level = 0;

    const draw = (now: number) => {
      const goal = Math.min(Math.max(level - top, 0), end);
      y = follow(y, goal, Math.min((now - last) / 1000, 0.1));
      last = now;
      const behind = goal - y;
      if (behind !== 0) side = Math.sign(behind);
      ember.style.transform = `translateY(${y.toFixed(1)}px)`;
      ember.toggleAttribute("data-on", y > 1);
      // The tail points to where the spark comes from, and is longer the faster it is.
      const length = 0.3 + 0.7 * Math.min(Math.abs(behind) / FAR, 1);
      tail.style.transform = `scaleY(${(length * side).toFixed(3)})`;
      done.style.transform = `scaleY(${(y / height).toFixed(5)})`;
      for (const mark of marks) mark.element.toggleAttribute("data-lit", y > 1 && y >= mark.y - 1);
      if (!hit && y >= end - 1) {
        hit = true;
        const goalLine = box.querySelector("[data-guide-end]")?.getBoundingClientRect();
        if (goalLine) strike({ x: goalLine.left + 2, y: goalLine.top + 2, power: 0.8 });
      }
      frame = behind === 0 ? 0 : requestAnimationFrame(draw);
    };
    const wake = () => {
      // Read here, where nothing on the page has changed yet. After a change, as in `draw`, the
      // browser would have to lay out the page before it could answer.
      level = scrollY + innerHeight * LEVEL;
      if (frame || !shown) return;
      last = performance.now();
      frame = requestAnimationFrame(draw);
    };
    const measure = () => {
      // Where it is when it has come to rest: a panel that is still sliding in is a little lower.
      const at = (element: Element | null): number =>
        element instanceof HTMLElement && element !== box
          ? element.offsetTop + at(element.offsetParent)
          : 0;
      top = box.getBoundingClientRect().top + scrollY;
      shown = ember.offsetParent !== null; // on a narrow window it is not there
      marks = [...box.querySelectorAll(".guide-mark")].map((element) => ({
        element,
        y: at(element),
      }));
      const last = box.querySelector("[data-guide-end]");
      end = last ? at(last) : box.offsetHeight;
      // Asking for it in every frame would make the browser lay out the page twice in each.
      height = done.offsetHeight || 1;
      wake();
    };

    const size = new ResizeObserver(measure);
    size.observe(box);
    addEventListener("scroll", wake, { passive: true });
    return () => {
      size.disconnect();
      cancelAnimationFrame(frame);
      removeEventListener("scroll", wake);
    };
  }, []);

  return (
    <div ref={area} data-size={size} data-ends={ends || undefined} className="guide">
      {children}
      <div aria-hidden="true" className="guide-lines">
        <div ref={line} className="guide-done" />
      </div>
      <div ref={spark} aria-hidden="true" className="guide-spark">
        <i />
      </div>
    </div>
  );
}

/** A small hexagon that lights up when the spark arrives. */
function Knot({ side }: { side: "left" | "right" }) {
  return (
    <svg data-side={side} viewBox="-10 -11 20 22" className="guide-knot">
      <path d="M0-10 8.7-5V5L0 10-8.7 5V-5Z" />
      <path d="M0-3.6 3.1-1.8V1.8L0 3.6-3.1 1.8V-1.8Z" />
    </svg>
  );
}

/** Where a section begins: a line across the page, with a hexagon on each line of the `Guide`. */
export function GuideMark({ className = "top-0" }: { className?: string }) {
  return (
    <div aria-hidden="true" className={`guide-mark ${className}`}>
      <div className="guide-run">
        <i />
      </div>
      <Knot side="left" />
      <Knot side="right" />
    </div>
  );
}
