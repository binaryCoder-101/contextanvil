"use client";

import { useEffect, useRef } from "react";
import { burst } from "@/lib/burst";
import { onStrike } from "@/lib/forge";

/** Shows the sparks of the blows that hit this place. It fills its positioned parent. */
export function SparkLayer() {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const layer = ref.current;
    if (!layer || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    return onStrike(({ x, y, power, width = 0 }) => {
      const { left, top, right, bottom } = layer.getBoundingClientRect();
      if (x < left || x > right || y < top || y > bottom) return;
      if (!width) return burst(layer, x - left, y - top, power);
      // Something wide, like a line of text: nothing flies through it, only away from it.
      burst(layer, x - left - width / 2, y - top, power * 0.55, -1);
      burst(layer, x - left + width / 2, y - top, power * 0.55, 1);
    });
  }, []);

  return (
    <div
      ref={ref}
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 overflow-hidden"
    />
  );
}
