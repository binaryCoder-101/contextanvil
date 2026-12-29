"use client";

import { type RefObject, useCallback, useEffect, useState } from "react";
import { isQuiet } from "./forge";

/**
 * Whether something may move by itself: it is on the screen, the visitor has not taken over or
 * paused it, and has not asked for less motion. Everything that moves for more than a few seconds
 * needs a way to stop it, so show `playing` with a button that calls `setPlaying`.
 */
export function useAutoplay(ref: RefObject<HTMLElement | null>, threshold: number) {
  const [playing, setPlaying] = useState(false);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    if (!ref.current) return;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let first = !calm && !isQuiet();
    const seen = new IntersectionObserver(
      (entries) => {
        // On a busy computer several reports come at once. Only the last one is still true.
        const now = entries.at(-1)?.isIntersecting ?? false;
        setVisible(now);
        if (now && first) {
          first = false;
          setPlaying(true);
        }
      },
      { threshold },
    );
    seen.observe(ref.current);
    return () => seen.disconnect();
  }, [ref, threshold]);

  const pause = useCallback(() => setPlaying(false), []);
  return { playing, visible, running: playing && visible, setPlaying, pause };
}
