const whole = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });

export const formatTokens = (n: number) => whole.format(n);

/** 5506, 1993 → "−64%". Nothing saved (or nothing there) is "0%". */
export function formatSaving(before: number, after: number): string {
  if (before <= 0 || after >= before) return "0%";
  return `−${Math.round((1 - after / before) * 100)}%`;
}

/** 3, 999, 1.2K. */
export const formatStars = (stars: number) =>
  new Intl.NumberFormat("en-US", { notation: "compact" }).format(stars);

export const formatPercent = (share: number) => `${Math.round(share * 100)}%`;

/** One prompt costs far less than a cent, so prices are shown for 1,000 requests. */
export const formatCostPer1000 = (usd: number) => `$${(usd * 1000).toFixed(2)}`;

export const formatMs = (ms: number) =>
  ms >= 1000
    ? `${(ms / 1000).toFixed(1)} s`
    : ms >= 10
      ? `${Math.round(ms)} ms`
      : `${ms.toFixed(1)} ms`;

/** "1 tool", "2 tools". */
export const plural = (n: number, word: string) =>
  `${formatTokens(n)} ${word}${n === 1 ? "" : "s"}`;

export function formatWait(seconds: number): string {
  if (seconds < 120) return plural(Math.ceil(seconds), "second");
  return plural(Math.ceil(seconds / 60), "minute");
}
