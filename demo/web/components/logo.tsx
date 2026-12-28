/** The anvil, in the brand color. */
export function Logo({ className }: { className?: string }) {
  return (
    <svg viewBox="4 9 24 15" aria-hidden="true" className={className}>
      <path d="M5 11h22v3c-4 0-7 2-8 5h2v4H10v-4h3c0-3-3-5-8-5z" fill="var(--brand)" />
    </svg>
  );
}
