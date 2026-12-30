"use client";

import Link from "next/link";
import { GITHUB_URL } from "@/lib/links";
import { useWidePage } from "@/lib/use-wide-page";
import { GitHubMark } from "./github-mark";
import { Logo } from "./logo";
import { NavLinks } from "./nav-links";
import { ThemeToggle } from "./theme-toggle";

/** It floats along while scrolling, except on a phone, where it would take too much room. */
export function SiteHeader() {
  const wide = useWidePage();
  return (
    <header data-wide={wide} className="pointer-events-none z-40 px-3 pt-3 sm:sticky sm:top-0">
      <div className="floating-bar pointer-events-auto relative mx-auto flex max-w-[69rem] flex-wrap items-center gap-x-4 overflow-hidden rounded-3xl py-1.5 pr-2 pl-4 sm:rounded-full">
        <Link
          href="/"
          className="group flex items-center gap-2 rounded-full py-1 font-semibold tracking-tight"
        >
          <Logo className="h-4 w-6 transition-transform duration-500 ease-out group-hover:-translate-y-0.5" />
          ContextAnvil
        </Link>
        <nav
          aria-label="Main"
          className="relative isolate order-last -ml-3 flex w-full sm:absolute sm:left-1/2 sm:order-none sm:ml-0 sm:w-auto sm:-translate-x-1/2"
        >
          <NavLinks />
        </nav>
        <div className="ml-auto flex items-center gap-1">
          <ThemeToggle />
          <a
            href={GITHUB_URL}
            className="group flex items-center gap-2 rounded-full bg-foreground px-3.5 py-1.5 text-sm font-medium text-background shadow-[0_0_0_1px_var(--border)] transition-opacity duration-300 hover:opacity-90"
          >
            <GitHubMark className="size-4 transition-transform duration-500 ease-out group-hover:-rotate-12" />
            GitHub
          </a>
        </div>
        <span
          aria-hidden="true"
          className="scroll-progress absolute inset-x-5 bottom-0 h-px bg-linear-to-r from-transparent via-hot to-hot"
        />
      </div>
    </header>
  );
}
