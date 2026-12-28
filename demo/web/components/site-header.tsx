import Link from "next/link";
import { GITHUB_URL } from "@/lib/links";
import { Logo } from "./logo";
import { NavLinks } from "./nav-links";
import { ThemeToggle } from "./theme-toggle";

/** It stays in view while scrolling, except on a phone, where it would take too much room. */
export function SiteHeader() {
  return (
    <header className="z-40 sm:sticky sm:top-0 border-b bg-background/85 backdrop-blur-md">
      <div className="mx-auto flex max-w-screen-2xl flex-wrap items-center gap-x-4 px-4 py-2 sm:px-6">
        <Link href="/" className="flex items-center gap-2 rounded-md py-1 font-semibold">
          <Logo className="h-4 w-6" />
          ContextAnvil
        </Link>
        <nav
          aria-label="Main"
          className="order-last -mx-2 flex w-full sm:order-none sm:mx-0 sm:w-auto"
        >
          <NavLinks />
        </nav>
        <div className="ml-auto flex items-center gap-1">
          <a
            href={GITHUB_URL}
            className="rounded-md px-2 py-1.5 text-sm text-muted-foreground transition-colors hover:text-foreground"
          >
            GitHub
          </a>
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}
