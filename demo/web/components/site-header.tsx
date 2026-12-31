"use client";

import { Package, Star } from "lucide-react";
import Link from "next/link";
import { formatStars } from "@/lib/format";
import { GITHUB_URL, PYPI_URL } from "@/lib/links";
import { useWidePage } from "@/lib/use-wide-page";
import { GitHubMark } from "./github-mark";
import { Logo } from "./logo";
import { NavLinks } from "./nav-links";
import { ThemeToggle } from "./theme-toggle";

interface SiteHeaderProps {
  /** Stars on GitHub, if they are known. */
  stars?: number;
}

/** It floats along while scrolling, except on a phone, where it would take too much room. */
export function SiteHeader({ stars }: SiteHeaderProps) {
  const wide = useWidePage();
  return (
    <header data-wide={wide} className="pointer-events-none z-40 px-3 pt-3 sm:sticky sm:top-0">
      <div className="floating-bar pointer-events-auto relative mx-auto flex max-w-[69rem] flex-wrap items-center gap-x-2 sm:gap-x-4 overflow-hidden rounded-3xl py-1.5 pr-2 pl-4 sm:rounded-full">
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
          <a
            href={PYPI_URL}
            // Only where it leaves the menu in the middle enough room. The first page and the footer have it too.
            className="hidden items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-muted-foreground transition-colors duration-300 hover:text-foreground min-[60rem]:flex"
          >
            <Package className="size-4" aria-hidden="true" />
            PyPI
          </a>
          <ThemeToggle />
          <a
            href={GITHUB_URL}
            className="star-button group flex h-8 items-center gap-2 rounded-full px-3 text-sm font-medium sm:px-3.5"
          >
            <GitHubMark className="size-4 transition-transform duration-500 ease-out group-hover:-rotate-12" />
            GitHub
            {stars !== undefined && (
              // Not where it would push the button below the logo, or into the menu in the middle. There
              // is room for a longer number, like 1.2K, too.
              <span className="flex items-center gap-1.5 text-(--star-text) tabular-nums before:mr-1 before:h-3.5 before:w-px before:bg-foreground/20 max-[24.25rem]:hidden sm:max-[50rem]:hidden">
                <Star className="size-3.5 fill-current" aria-hidden="true" />
                {formatStars(stars)}
                <span className="sr-only">{stars === 1 ? " star" : " stars"}</span>
              </span>
            )}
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
