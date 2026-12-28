import { ArrowRight } from "lucide-react";

/** "From → to", drawn: the web font has no arrow, and a replacement font may have none either. */
export function To() {
  return (
    <>
      <ArrowRight className="mx-1 inline size-[0.75em] align-baseline" aria-hidden="true" />
      <span className="sr-only"> to </span>
    </>
  );
}
