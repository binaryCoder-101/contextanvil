import { z } from "zod";
import type { PromptInput } from "./api";

/** The API's limits, checked here too so a mistake is explained while typing. */
const LIMITS = { history: 200, docs: 200, tools: 300, bytes: 1_000_000 };

const message = z.strictObject({ role: z.enum(["user", "assistant"]), content: z.string() });
const doc = z.strictObject({ id: z.string().min(1), text: z.string() });
const tool = z.strictObject({
  type: z.literal("function").default("function"),
  function: z.strictObject({
    name: z.string().min(1),
    description: z.string().default(""),
    parameters: z.record(z.string(), z.unknown()).default({}),
  }),
});

const promptInput = z.strictObject({
  system: z.string().default(""),
  history: z.array(message).max(LIMITS.history).default([]),
  docs: z.array(doc).max(LIMITS.docs).default([]),
  tools: z.array(tool).max(LIMITS.tools).default([]),
  query: z.string().min(1, "the question is missing"),
});

export type Checked = { ok: true; input: PromptInput } | { ok: false; problems: string[] };

/** Checks something that should be a prompt input. Problems say where they are. */
export function checkInput(value: unknown): Checked {
  const result = promptInput.safeParse(value);
  if (!result.success) {
    const problems = result.error.issues
      .slice(0, 5)
      .map(({ path, message }) => (path.length ? `${path.join(".")}: ${message}` : message));
    return { ok: false, problems };
  }
  const bytes = new TextEncoder().encode(JSON.stringify(result.data)).length;
  if (bytes > LIMITS.bytes)
    return { ok: false, problems: ["This is too large: the limit is 1 MB."] };
  return { ok: true, input: result.data };
}

export function checkJson(text: string): Checked {
  let value: unknown;
  try {
    value = JSON.parse(text);
  } catch (error) {
    const reason = error instanceof Error ? error.message : "unknown reason";
    return { ok: false, problems: [`This is not valid JSON: ${reason}`] };
  }
  return checkInput(value);
}

export interface FormFields {
  system: string;
  chat: string;
  docs: string;
  query: string;
}

/**
 * The simple form. Documents are separated by a line with `---`; every chat message starts with
 * `User:` or `Assistant:` on a new line.
 */
export function checkForm(fields: FormFields): Checked {
  const history: { role: string; content: string }[] = [];
  for (const line of fields.chat.split("\n")) {
    const start = /^\s*(user|assistant):\s*(.*)$/i.exec(line);
    const last = history.at(-1);
    if (start) history.push({ role: (start[1] ?? "").toLowerCase(), content: start[2] ?? "" });
    else if (last) last.content += `\n${line}`;
    else if (line.trim()) {
      return {
        ok: false,
        problems: ["Chat: the first line must start with “User:” or “Assistant:”."],
      };
    }
  }
  const docs = fields.docs
    .split(/^\s*---\s*$/m)
    .map((text) => text.trim())
    .filter((text) => text !== "")
    .map((text, i) => ({ id: `document-${i + 1}`, text }));
  return checkInput({
    system: fields.system.trim(),
    history: history.map((m) => ({ ...m, content: m.content.trim() })),
    docs,
    query: fields.query.trim(),
  });
}
