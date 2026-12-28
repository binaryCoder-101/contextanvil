import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { getHealth } from "@/lib/api";

export const SLOW_AFTER_MS = 1500;
const RETRY_EVERY_MS = 3000;
const MAX_RETRIES = 30; // a sleeping server needs up to a minute or two

/** Whether the server is awake. The other requests wait for it. */
export function useHealth() {
  const health = useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) => getHealth(signal),
    retry: MAX_RETRIES,
    retryDelay: RETRY_EVERY_MS,
  });
  const [slow, setSlow] = useState(false);
  const { isPending } = health;
  useEffect(() => {
    if (!isPending) return;
    const timer = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => {
      clearTimeout(timer);
      setSlow(false);
    };
  }, [isPending]);
  return { ...health, isWakingUp: isPending && slow };
}
