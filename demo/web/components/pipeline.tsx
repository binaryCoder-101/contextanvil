import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import type { ReactNode } from "react";

export interface Step {
  name: string;
  summary: string;
  details: ReactNode;
}

/** The steps from input to prompt, joined by a line. Each one opens to a longer explanation. */
export function Pipeline({ steps }: { steps: Step[] }) {
  return (
    <Accordion type="multiple" defaultValue={["allocate"]}>
      {steps.map(({ name, summary, details }, i) => (
        <AccordionItem key={name} value={name} className="relative pl-13 not-last:border-b-0">
          {/* The line to the next step. The last one has none. */}
          {i < steps.length - 1 && (
            <span aria-hidden="true" className="absolute top-6 -bottom-6 left-4 w-px bg-border" />
          )}
          <span
            aria-hidden="true"
            className="absolute top-3 left-0 grid size-8 place-items-center rounded-full border bg-card font-mono text-sm text-brand"
          >
            {i + 1}
          </span>
          <AccordionTrigger className="items-center py-3">
            <span>
              <span className="block font-mono text-base">{name}</span>
              <span className="mt-0.5 block font-normal text-muted-foreground">{summary}</span>
            </span>
          </AccordionTrigger>
          <AccordionContent className="max-w-prose space-y-3 pb-5 text-base leading-relaxed">
            {details}
          </AccordionContent>
        </AccordionItem>
      ))}
    </Accordion>
  );
}
