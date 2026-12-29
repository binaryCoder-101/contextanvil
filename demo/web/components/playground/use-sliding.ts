import { useCallback, useEffect, useRef, useState } from "react";

/** Two changes within this time belong to one movement, and after it the movement is over. */
const REST_MS = 200;

/**
 * Whether something is being changed again and again, as by a slider that is dragged, and not only
 * once. Call `change` at every change.
 */
export function useSliding() {
  const [sliding, setSliding] = useState(false);
  const last = useRef(-Infinity);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);

  const change = useCallback(() => {
    const now = performance.now();
    setSliding(now - last.current < REST_MS);
    last.current = now;
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setSliding(false), REST_MS);
  }, []);
  return [sliding, change] as const;
}
