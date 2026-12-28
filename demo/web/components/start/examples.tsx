"use client";

import { CircleCheck, CircleX } from "lucide-react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { formatTokens } from "@/lib/format";
import { EXAMPLES } from "@/lib/press";
import { STRATEGY_INFO } from "@/lib/strategies";

/** The stored answers to the four examples, side by side. */
export function Examples() {
  return (
    <Tabs defaultValue="many-tools-agent" className="gap-0">
      <TabsList
        variant="line"
        className="h-auto w-full justify-start gap-x-6 gap-y-1 overflow-x-auto border-b p-0"
        aria-label="Examples"
      >
        {EXAMPLES.map(({ id, title }) => (
          <TabsTrigger
            key={id}
            value={id}
            className="flex-none px-0 py-3 text-base after:bottom-0! data-active:after:bg-brand!"
          >
            {title}
          </TabsTrigger>
        ))}
      </TabsList>
      {EXAMPLES.map(({ id, question, answers }) => (
        <TabsContent key={id} value={id} className="pt-8">
          <p className="max-w-3xl text-xl text-pretty">“{question}”</p>
          <ul className="mt-6 divide-y">
            {answers.map(({ strategy, tokens, correct, text }) => {
              const { label, description } = STRATEGY_INFO[strategy];
              return (
                <li
                  key={strategy}
                  className="grid gap-x-8 gap-y-2 py-5 leading-6 md:grid-cols-[15rem_1fr_6rem] "
                >
                  <div>
                    <p className={strategy === "contextanvil" ? "font-semibold text-brand" : ""}>
                      {label}
                      <span className="ml-2 text-sm font-normal text-muted-foreground tabular-nums">
                        {formatTokens(tokens)} tokens
                      </span>
                    </p>
                    <p className="mt-1 text-sm text-muted-foreground">{description}</p>
                  </div>
                  <p
                    className={`min-w-0 wrap-anywhere ${/^\w+\(\{/.test(text) ? "font-mono text-sm leading-6" : ""}`}
                  >
                    {text}
                  </p>
                  <p
                    className={`flex h-6 items-center gap-1.5 text-sm font-medium ${correct ? "text-good" : "text-critical"}`}
                  >
                    {correct ? (
                      <CircleCheck className="size-4" aria-hidden="true" />
                    ) : (
                      <CircleX className="size-4" aria-hidden="true" />
                    )}
                    {correct ? "Correct" : "Wrong"}
                  </p>
                </li>
              );
            })}
          </ul>
        </TabsContent>
      ))}
    </Tabs>
  );
}
