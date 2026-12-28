"use client";

import { useState } from "react";
import { GlidePill } from "@/components/glide-pill";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { formatTokens } from "@/lib/format";
import { EXAMPLES } from "@/lib/press";
import { STRATEGY_INFO } from "@/lib/strategies";
import { Verdict } from "./verdict";

/** The stored answers to the four examples, side by side. */
export function Examples() {
  const [chosen, setChosen] = useState("many-tools-agent");
  return (
    <Tabs value={chosen} onValueChange={setChosen} className="gap-0">
      <div className="-mx-4 overflow-x-auto px-4 [scrollbar-width:none]">
        <TabsList
          variant="line"
          className="relative isolate h-auto! gap-0 rounded-full! border bg-card p-1"
          aria-label="Examples"
        >
          {EXAMPLES.map(({ id, title }) => (
            <TabsTrigger
              key={id}
              value={id}
              className="flex-none rounded-full px-4 py-1.5 duration-300 after:hidden data-active:border-transparent!"
            >
              {title}
            </TabsTrigger>
          ))}
          <GlidePill chosen={chosen} className="rounded-full bg-foreground/9" />
        </TabsList>
      </div>
      {EXAMPLES.map(({ id, question, answers }) => (
        <TabsContent key={id} value={id} className="pt-8">
          <p className="appear max-w-3xl text-xl leading-snug tracking-tight text-pretty sm:text-2xl">
            “{question}”
          </p>
          <ul className="mt-7 grid gap-4 md:grid-cols-2">
            {answers.map(({ strategy, tokens, correct, text }, i) => {
              const { label, description } = STRATEGY_INFO[strategy];
              const own = strategy === "contextanvil";
              return (
                <li
                  key={strategy}
                  className={`appear surface spotlight flex flex-col p-5 sm:p-6 ${own ? "border-brand/45" : ""}`}
                  style={{ animationDelay: `${60 + i * 70}ms` }}
                >
                  <div className="flex items-start justify-between gap-4">
                    <p className="text-base">
                      <span className={own ? "font-semibold text-brand" : "font-medium"}>
                        {label}
                      </span>
                      <span className="ml-2 text-sm text-muted-foreground tabular-nums">
                        {formatTokens(tokens)} tokens
                      </span>
                      <span className="mt-0.5 block text-sm text-muted-foreground">
                        {description}
                      </span>
                    </p>
                    <Verdict correct={correct} />
                  </div>
                  <p
                    className={`mt-5 min-w-0 wrap-anywhere ${/^\w+\(\{/.test(text) ? "font-mono text-sm leading-6" : "text-base"}`}
                  >
                    {text}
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
