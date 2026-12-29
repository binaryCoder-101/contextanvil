import type { CSSProperties, ReactNode } from "react";
import { Eyebrow } from "./eyebrow";
import { Honeycomb } from "./honeycomb";

interface PageIntroProps {
  eyebrow: string;
  title: string;
  /** The second half of the headline, in fine italics. */
  after?: string;
  /** Both halves in one line if there is room, for a page where the tool below matters more. */
  compact?: boolean;
  children?: ReactNode;
  className?: string;
}

const wait = (ms: number) => ({ "--delay": `${ms}ms` }) as CSSProperties;

/** The top of an inner page: a label, a two-part headline and a short introduction. */
export function PageIntro(props: PageIntroProps) {
  const { eyebrow, title, after, compact = false, children, className = "" } = props;
  return (
    <div className={`relative ${className}`}>
      <Honeycomb side="right" className={compact ? "-top-72!" : "-top-40!"} />
      <div className="enter">
        <Eyebrow>{eyebrow}</Eyebrow>
      </div>
      <h1
        className={`display ${compact ? "mt-4 text-4xl sm:text-5xl" : "mt-5 text-4xl sm:text-6xl"}`}
      >
        <span className="enter inline-block" style={wait(90)}>
          {title}
        </span>
        {after && (
          <>
            {" "}
            <span className={`enter w-fit ${compact ? "inline-block" : "block"}`} style={wait(200)}>
              <span className="accent-line block pb-1 text-balance">{after}</span>
            </span>
          </>
        )}
      </h1>
      {children && (
        <div
          className={`enter text-pretty text-muted-foreground ${compact ? "mt-2.5" : "mt-5 max-w-2xl text-lg"}`}
          style={wait(320)}
        >
          {children}
        </div>
      )}
    </div>
  );
}
