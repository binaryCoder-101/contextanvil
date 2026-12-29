import type { AssembleResponse, ItemDecision, PromptInput, Section, ShortTexts } from "./api";
import { SECTION_INFO } from "./sections";

export type Column = "kept" | "compressed" | "dropped";
export const COLUMNS: readonly Column[] = ["kept", "compressed", "dropped"];

/** One item of the prompt, ready to be shown as a card. */
export interface Item {
  /** The same for one item at every budget: this is how a card finds its way to a new column. */
  key: string;
  /** Its place in its section of the input; null for the summary, which is not in the input. */
  index: number | null;
  column: Column;
  title: string;
  decision: ItemDecision;
}

/** The API gives this id to the text that stands in for old messages. */
const SUMMARY_ID = "history-summary";

function columnOf(decision: ItemDecision["decision"]): Column {
  if (decision === "full") return "kept";
  return decision === "dropped" ? "dropped" : "compressed";
}

function titleOf(d: ItemDecision): string {
  if (d.item_id === SUMMARY_ID) return "Summary of older messages";
  if (d.section === "history") return d.preview;
  if (d.section === "docs" || d.section === "tools") return d.item_id;
  return SECTION_INFO[d.section].label;
}

/** The report's decisions as cards. Within a section they come in the order of the input. */
export function toItems(decisions: readonly ItemDecision[]): Item[] {
  const next = new Map<Section, number>();
  return decisions.map((decision) => {
    const isSummary = decision.item_id === SUMMARY_ID;
    const index = isSummary ? null : (next.get(decision.section) ?? 0);
    if (index !== null) next.set(decision.section, index + 1);
    return {
      key: `${decision.section}-${index ?? "summary"}`,
      index,
      column: columnOf(decision.decision),
      title: titleOf(decision),
      decision,
    };
  });
}

/** The cards of one column, best score first. */
export function inColumn(items: readonly Item[], column: Column, section: Section | null): Item[] {
  return items
    .filter((i) => i.column === column && (section === null || i.decision.section === section))
    .sort((a, b) => b.decision.score - a.decision.score);
}

const asJson = (value: unknown) => JSON.stringify(value, null, 2);

/** The text the item had in the input. */
export function textBefore(item: Item, input: PromptInput): string | null {
  if (item.index === null) return null;
  switch (item.decision.section) {
    case "system":
      return input.system ?? null;
    case "query":
      return input.query;
    case "history":
      return input.history?.[item.index]?.content ?? null;
    case "docs":
      return input.docs?.[item.index]?.text ?? null;
    case "tools": {
      const tool = input.tools?.[item.index];
      return tool ? asJson(tool) : null;
    }
  }
}

/** The text the item has in the finished prompt; null if it is not in there. */
export function textAfter(item: Item, input: PromptInput, output: AssembleResponse): string | null {
  const { decision, item_id: id, section, preview } = item.decision;
  if (decision === "dropped") return null;
  if (decision === "full") return textBefore(item, input);
  const texts = output.messages.map((m) => m.content);
  if (decision === "summarized") return texts.find((t) => t.startsWith("Summary of ")) ?? null;
  if (section === "tools") {
    const tool = output.tools.find((t) => t.function.name === id);
    return tool ? asJson(tool) : null;
  }
  if (section === "docs") {
    const start = `<document id="${id}">\n`;
    const text = texts.find((t) => t.includes(start));
    const from = text === undefined ? -1 : text.indexOf(start) + start.length;
    const to = text?.indexOf("\n</document>", from) ?? -1;
    return text !== undefined && to >= 0 ? text.slice(from, to) : null;
  }
  return texts.find((t) => t.startsWith(preview)) ?? null;
}

/** The same from the stored texts; `text_key` in `export_examples.py` makes the names. */
export function storedTextAfter(item: Item, texts: ShortTexts): string | null {
  const { section, item_id: id, tokens_final: tokens } = item.decision;
  const text = texts[`${section}/${id}/${tokens}`];
  if (text === undefined) return null;
  return typeof text === "string" ? text : asJson(text);
}
