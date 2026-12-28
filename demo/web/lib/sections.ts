import { FileText, MessageCircleQuestion, MessagesSquare, ScrollText, Wrench } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { Section } from "./api";

/** The five parts of a prompt, in the order they are shown everywhere. */
export const SECTIONS: readonly Section[] = ["system", "history", "docs", "tools", "query"];

/** A section's name, icon and color. The color is never the only sign: a name or icon is near. */
export const SECTION_INFO: Record<Section, { label: string; icon: LucideIcon; color: string }> = {
  system: { label: "System prompt", icon: ScrollText, color: "var(--section-system)" },
  history: { label: "Chat history", icon: MessagesSquare, color: "var(--section-history)" },
  docs: { label: "Documents", icon: FileText, color: "var(--section-docs)" },
  tools: { label: "Tools", icon: Wrench, color: "var(--section-tools)" },
  query: { label: "Question", icon: MessageCircleQuestion, color: "var(--section-query)" },
};
