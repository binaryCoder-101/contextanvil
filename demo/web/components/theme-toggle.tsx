"use client";

import { Moon, Sun } from "lucide-react";
import { Button } from "@/components/ui/button";

/**
 * Runs before the first paint (see app/layout.tsx), so the page never flashes in the wrong colors.
 * The site is dark unless the visitor has chosen light before. The class "motion" says that
 * things may wait, hidden, until they scroll into view.
 */
export const THEME_SCRIPT = `(() => {
  let light = false;
  try { light = localStorage.getItem("theme") === "light"; } catch {}
  document.documentElement.classList.toggle("dark", !light);
  document.documentElement.style.colorScheme = light ? "light" : "dark";
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  document.documentElement.classList.toggle("motion", !calm);
})()`;

function toggleTheme() {
  const dark = document.documentElement.classList.toggle("dark");
  document.documentElement.style.colorScheme = dark ? "dark" : "light";
  try {
    localStorage.setItem("theme", dark ? "dark" : "light");
  } catch {
    // Storage can be switched off; the choice then lasts until the page is closed.
  }
}

export function ThemeToggle() {
  return (
    <Button
      variant="ghost"
      size="icon"
      className="rounded-full"
      onClick={toggleTheme}
      aria-label="Switch light and dark"
    >
      <Sun className="hidden dark:block" />
      <Moon className="dark:hidden" />
    </Button>
  );
}
