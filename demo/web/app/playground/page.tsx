import type { Metadata } from "next";
import { Playground } from "@/components/playground/playground";
import { Providers } from "@/components/playground/providers";

export const metadata: Metadata = {
  title: "Playground",
  description: "Set a token budget and see what ContextAnvil keeps, shortens and drops.",
};

export default function PlaygroundPage() {
  return (
    <Providers>
      <Playground />
    </Providers>
  );
}
