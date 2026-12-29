import type { ReactNode } from "react";

const LINE = "h-px w-10 from-hot to-transparent";

interface EyebrowProps {
  index?: string;
  /** With a line on both sides, for a label in the middle of the page. */
  centered?: boolean;
  children: ReactNode;
}

/** The small label over a headline: a number in a ring, a short line, and a word in capitals. */
export function Eyebrow({ index, centered = false, children }: EyebrowProps) {
  return (
    <p
      className={`flex items-center gap-3 font-mono text-[0.7rem] tracking-[0.2em] text-muted-foreground uppercase ${centered ? "justify-center" : ""}`}
    >
      {index && (
        <span className="rounded-full border px-2 py-0.5 tracking-normal text-foreground/85">
          {index}
        </span>
      )}
      <span
        aria-hidden="true"
        className={`${LINE} ${centered ? "bg-linear-to-l" : "bg-linear-to-r"}`}
      />
      {children}
      {centered && <span aria-hidden="true" className={`${LINE} bg-linear-to-r`} />}
    </p>
  );
}
