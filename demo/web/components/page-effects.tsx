"use client";

import { usePathname } from "next/navigation";
import { useEffect } from "react";

const COUNT_MS = 1100;

/** Lets the number in this element run up from zero to what the page says. */
function countUp(element: Element) {
  // The text node is changed, not replaced, because React still holds on to it.
  const node = element.firstChild;
  const end = node?.nodeValue ?? "";
  const value = Number(end.replace(/[^\d]/g, ""));
  if (!node || !value) return;
  const begin = performance.now();
  const tick = (now: number) => {
    const t = Math.min(Math.max((now - begin) / COUNT_MS, 0), 1);
    const shown = Math.round(value * (1 - (1 - t) ** 4));
    node.nodeValue = t < 1 ? end.replace(/[\d,]+/, shown.toLocaleString("en-US")) : end;
    if (t < 1) requestAnimationFrame(tick);
  };
  tick(begin);
}

/**
 * The two effects every page shares: what has `data-reveal` rises when it scrolls into view, and
 * what has the class `spotlight` is lit where the pointer is. The styles are in globals.css. One
 * component for the whole page keeps the panels themselves free of JavaScript.
 */
export function PageEffects() {
  const path = usePathname();

  useEffect(() => {
    if (!document.documentElement.classList.contains("motion")) return;
    const seen = new IntersectionObserver(
      (entries) => {
        for (const { target, isIntersecting, boundingClientRect } of entries) {
          // Also what is above the screen, for example after a reload in the middle of the page.
          if (!isIntersecting && boundingClientRect.top > 0) continue;
          seen.unobserve(target);
          target.setAttribute("data-shown", "");
          target.querySelectorAll("[data-count]").forEach(countUp);
        }
      },
      { rootMargin: "0px 0px -8% 0px" },
    );
    document
      .querySelectorAll("[data-reveal]:not([data-shown])")
      .forEach((element) => seen.observe(element));
    return () => seen.disconnect();
  }, [path]);

  useEffect(() => {
    const light = (event: PointerEvent) => {
      const panel = (event.target as Element | null)?.closest?.<HTMLElement>(".spotlight");
      if (!panel || event.pointerType === "touch") return;
      const box = panel.getBoundingClientRect();
      panel.style.setProperty("--mx", `${event.clientX - box.left}px`);
      panel.style.setProperty("--my", `${event.clientY - box.top}px`);
    };
    document.addEventListener("pointermove", light, { passive: true });
    return () => document.removeEventListener("pointermove", light);
  }, []);

  return null;
}
