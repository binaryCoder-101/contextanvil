"use client";

import { PencilLine } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import type { PromptInput } from "@/lib/api";
import { checkForm, checkJson, type FormFields } from "@/lib/custom-input";

const FIELDS: { name: keyof FormFields; label: string; help?: string; rows: number }[] = [
  { name: "query", label: "Question", rows: 2 },
  { name: "docs", label: "Documents", help: "Put a line with --- between them.", rows: 7 },
  {
    name: "chat",
    label: "Chat so far",
    help: "Start each message with User: or Assistant:.",
    rows: 5,
  },
  { name: "system", label: "System prompt", rows: 2 },
];

const TEMPLATE = JSON.stringify(
  {
    system: "You are a helpful assistant.",
    history: [{ role: "user", content: "Hi!" }],
    docs: [{ id: "faq-1", text: "Refunds take 5 days." }],
    tools: [
      {
        type: "function",
        function: {
          name: "lookup_order",
          description: "Look up an order by its number.",
          parameters: { type: "object", properties: { order_id: { type: "string" } } },
        },
      },
    ],
    query: "How long does a refund take?",
  },
  null,
  2,
);

interface Props {
  onSubmit: (input: PromptInput) => void;
  /** The content of the chosen example, as a start for the JSON editor. */
  example: PromptInput | undefined;
  /** Whether an own prompt is shown at the moment. */
  chosen: boolean;
}

export function CustomInput({ onSubmit, example, chosen }: Props) {
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState("form");
  const [fields, setFields] = useState<FormFields>({ query: "", docs: "", chat: "", system: "" });
  const [json, setJson] = useState(TEMPLATE);
  const [problems, setProblems] = useState<string[]>([]);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const checked = mode === "form" ? checkForm(fields) : checkJson(json);
    setProblems(checked.ok ? [] : checked.problems);
    if (!checked.ok) return;
    onSubmit(checked.input);
    setOpen(false);
  }

  function loadExample() {
    if (!example) return;
    const { system, history, docs, tools, query } = example;
    setJson(JSON.stringify({ system, history, docs, tools, query }, null, 2));
  }

  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild>
        <button
          type="button"
          data-chosen={chosen || undefined}
          className="chosen-edge flex w-full cursor-pointer items-center gap-2 px-4 py-2.5 text-left transition-colors duration-300 outline-none hover:bg-secondary/50 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset data-chosen:bg-secondary/70"
        >
          <PencilLine className="size-3.5 text-muted-foreground" aria-hidden="true" />
          Paste your own
          {chosen && <span className="ml-auto text-xs text-muted-foreground">is shown</span>}
        </button>
      </SheetTrigger>
      <SheetContent className="overflow-y-auto data-[side=right]:w-full data-[side=right]:sm:max-w-xl">
        <SheetHeader>
          <SheetTitle>Your own prompt</SheetTitle>
          <SheetDescription>
            It is sent to the demo server to build the prompt and is not stored there.
          </SheetDescription>
        </SheetHeader>
        <form onSubmit={submit} className="flex flex-1 flex-col gap-4 px-4 pb-4" noValidate>
          <Tabs value={mode} onValueChange={setMode} className="flex-1">
            <TabsList>
              <TabsTrigger value="form">Form</TabsTrigger>
              <TabsTrigger value="json">JSON, with tools</TabsTrigger>
            </TabsList>
            <TabsContent value="form" className="space-y-4 pt-2">
              {FIELDS.map(({ name, label, help, rows }) => (
                <div key={name}>
                  <label htmlFor={`own-${name}`} className="font-medium">
                    {label}
                  </label>
                  {help && (
                    <p id={`own-${name}-help`} className="text-xs text-muted-foreground">
                      {help}
                    </p>
                  )}
                  <Textarea
                    id={`own-${name}`}
                    aria-describedby={help ? `own-${name}-help` : undefined}
                    rows={rows}
                    value={fields[name]}
                    onChange={(e) => setFields({ ...fields, [name]: e.target.value })}
                    className="mt-1.5 field-sizing-fixed"
                  />
                </div>
              ))}
            </TabsContent>
            <TabsContent value="json" className="flex flex-col gap-2 pt-2">
              <div className="flex items-center justify-between gap-2">
                <label htmlFor="own-json" className="font-medium">
                  JSON
                </label>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={loadExample}
                  disabled={!example}
                >
                  Fill in the chosen example
                </Button>
              </div>
              <Textarea
                id="own-json"
                rows={24}
                spellCheck={false}
                value={json}
                onChange={(e) => setJson(e.target.value)}
                className="field-sizing-fixed font-mono text-xs md:text-xs"
              />
            </TabsContent>
          </Tabs>
          {problems.length > 0 && (
            <ul role="alert" className="space-y-1 rounded-lg border border-critical/40 p-3 text-sm">
              {problems.map((problem) => (
                <li key={problem}>{problem}</li>
              ))}
            </ul>
          )}
          <Button type="submit" size="lg">
            Build this prompt
          </Button>
        </form>
      </SheetContent>
    </Sheet>
  );
}
