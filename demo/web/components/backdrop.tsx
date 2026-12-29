"use client";

import { useEffect } from "react";
import { strike } from "@/lib/forge";
import { SparkLayer } from "./spark-layer";

/** What a click should not be a strike on, because it already does something. */
const BUSY = "a, button, input, textarea, select, label, summary, pre, [role=tab], .surface";
/** A panel that shows sparks of its own. There a click is a strike again. */
const ANVIL = "[data-anvil]";

/**
 * The sparks that fly behind every page, from a click on it or from a blow of the press. The
 * hexagons belong to the first section of the start page (start/honeycomb.tsx).
 */
export function Backdrop() {
  useEffect(() => {
    const press = (event: PointerEvent) => {
      if (!(event.target instanceof Element)) return;
      const nearest = event.target.closest(`${BUSY}, ${ANVIL}`);
      if (nearest && !nearest.matches(ANVIL)) return;
      strike({ x: event.clientX, y: event.clientY, power: 0.7 });
    };
    addEventListener("pointerdown", press, { passive: true });
    return () => removeEventListener("pointerdown", press);
  }, []);

  return (
    <div aria-hidden="true" className="backdrop">
      <SparkLayer />
    </div>
  );
}
