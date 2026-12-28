"use client";

import { useEffect, useRef } from "react";

const CHOSEN = "[aria-current], [data-state=active]";

/**
 * The mark behind the chosen link or tab of the group around it. It glides to the next one when
 * `chosen` changes. The group needs the classes `relative isolate`.
 */
export function GlidePill({ chosen, className }: { chosen: string; className: string }) {
  const ref = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const pill = ref.current;
    const group = pill?.parentElement;
    if (!pill || !group) return;
    const place = () => {
      const target = group.querySelector<HTMLElement>(CHOSEN);
      pill.style.opacity = target ? "1" : "0";
      if (!target) return;
      pill.style.transform = `translate(${target.offsetLeft}px, ${target.offsetTop}px)`;
      pill.style.width = `${target.offsetWidth}px`;
      pill.style.height = `${target.offsetHeight}px`;
      // The first time it is just there; only later moves glide.
      requestAnimationFrame(() => pill.setAttribute("data-ready", ""));
    };
    place();
    const size = new ResizeObserver(place);
    size.observe(group);
    return () => size.disconnect();
  }, [chosen]);

  return <span ref={ref} aria-hidden="true" className={`glide-pill ${className}`} />;
}
