import { type RefObject, useEffect } from "react";

/**
 * Marks an element with `data-away` while it is far from the screen. Its endless animations rest
 * then (globals.css): nobody sees them, but the browser would still work for them in every frame.
 */
export function useAway(ref: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const seen = new IntersectionObserver(
      (entries) => element.toggleAttribute("data-away", !entries.at(-1)?.isIntersecting),
      { rootMargin: "120px" },
    );
    seen.observe(element);
    return () => seen.disconnect();
  }, [ref]);
}
