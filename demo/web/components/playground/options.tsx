"use client";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import type { Toggles } from "@/lib/api";

export const DEFAULT_TOGGLES: Toggles = {
  reranker: false,
  tool_retrieval: true,
  compression: true,
  history_summary: false,
  ordering: "cache_friendly",
};

export const isDefault = (toggles: Toggles) =>
  (Object.keys(DEFAULT_TOGGLES) as (keyof Toggles)[]).every(
    (name) => toggles[name] === DEFAULT_TOGGLES[name],
  );

const SWITCHES = [
  {
    name: "tool_retrieval",
    label: "Score the tools",
    help: "Off: every tool counts the same.",
  },
  {
    name: "compression",
    label: "Shorten items",
    help: "Off: an item is kept whole or dropped.",
  },
  {
    name: "history_summary",
    label: "Summarize old messages",
    help: "One short summary can replace them.",
  },
  {
    name: "reranker",
    label: "Reranker for documents",
    help: "A small model judges each one.",
  },
] as const;

interface Props {
  toggles: Toggles;
  onChange: (toggles: Toggles) => void;
  isCustom: boolean;
}

export function Options({ toggles, onChange, isCustom }: Props) {
  return (
    <fieldset>
      <legend className="caps mb-3">Options</legend>
      <div className="divide-y rounded-xl border bg-card">
        {SWITCHES.map(({ name, label, help }) => {
          // For a visitor's own chat a model would have to write one again at every change.
          const unavailable = isCustom && name === "history_summary";
          return (
            <div key={name} className="flex items-center justify-between gap-3 px-4 py-2">
              <div>
                <label htmlFor={name}>{label}</label>
                <p id={`${name}-help`} className="text-xs text-muted-foreground">
                  {unavailable ? "Only for the examples, whose summary is ready." : help}
                </p>
              </div>
              <Switch
                id={name}
                aria-describedby={`${name}-help`}
                checked={toggles[name] && !unavailable}
                disabled={unavailable}
                onCheckedChange={(on) => onChange({ ...toggles, [name]: on })}
              />
            </div>
          );
        })}
        <div className="flex items-center justify-between gap-3 px-4 py-2.5">
          <label htmlFor="ordering">Order</label>
          <Select
            value={toggles.ordering}
            onValueChange={(value) =>
              onChange({
                ...toggles,
                ordering: value === "relevance" ? "relevance" : "cache_friendly",
              })
            }
          >
            <SelectTrigger id="ordering" size="sm">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="cache_friendly">Good for caching</SelectItem>
              <SelectItem value="relevance">Best first</SelectItem>
            </SelectContent>
          </Select>
        </div>
      </div>
    </fieldset>
  );
}
