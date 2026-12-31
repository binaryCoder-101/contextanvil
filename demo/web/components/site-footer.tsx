"use client";

import Link from "next/link";
import { docUrl, fileUrl, GITHUB_URL, PYPI_URL } from "@/lib/links";
import { useWidePage } from "@/lib/use-wide-page";
import { GitHubMark } from "./github-mark";
import { Logo } from "./logo";

const COLUMNS = [
  {
    title: "Explore",
    links: [
      { label: "Playground", href: "/playground" },
      { label: "Benchmarks", href: "/benchmarks" },
      { label: "How it works", href: "/how-it-works" },
    ],
  },
  {
    title: "Docs",
    links: [
      { label: "Getting started", href: docUrl("quickstart") },
      { label: "LiteLLM and LangGraph", href: docUrl("integrations") },
      { label: "Proxy", href: docUrl("proxy") },
      { label: "Tracing", href: docUrl("tracing") },
    ],
  },
  {
    title: "Project",
    links: [
      { label: "Package on PyPI", href: PYPI_URL },
      { label: "Benchmark details", href: docUrl("benchmarks") },
      { label: "Design decisions", href: docUrl("decisions") },
      { label: "Changelog", href: fileUrl("CHANGELOG.md") },
    ],
  },
];

const LINK = "text-muted-foreground transition-colors duration-300 hover:text-foreground";

export function SiteFooter() {
  const wide = useWidePage();
  return (
    <footer data-wide={wide} className="relative mt-10 border-t">
      <div
        aria-hidden="true"
        className="absolute inset-x-0 -top-px mx-auto h-px max-w-3xl bg-linear-to-r from-transparent via-hot/60 to-transparent"
      />
      <div className="page-wide mx-auto grid max-w-6xl gap-10 px-6 pt-14 pb-10 text-sm sm:grid-cols-2 lg:grid-cols-[1.4fr_repeat(3,1fr)]">
        <div className="max-w-xs">
          <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight">
            <Logo className="h-4 w-6" /> ContextAnvil
          </Link>
          <p className="mt-3 text-pretty text-muted-foreground">
            Fits chat history, documents and tools into a strict token budget, and tells you what it
            kept and why.
          </p>
          <a
            href={GITHUB_URL}
            className="mt-5 inline-flex items-center gap-2 rounded-full border px-3.5 py-1.5 transition-colors duration-300 hover:border-foreground/30"
          >
            <GitHubMark className="size-4" /> Code on GitHub
          </a>
        </div>
        {COLUMNS.map(({ title, links }) => (
          <nav key={title} aria-label={title}>
            <h2 className="font-mono text-[0.7rem] tracking-[0.2em] text-muted-foreground/80 uppercase">
              {title}
            </h2>
            <ul className="mt-4 space-y-2.5">
              {links.map(({ label, href }) => (
                <li key={label}>
                  {href.startsWith("/") ? (
                    <Link href={href} className={LINK}>
                      {label}
                    </Link>
                  ) : (
                    <a href={href} className={LINK}>
                      {label}
                    </a>
                  )}
                </li>
              ))}
            </ul>
          </nav>
        ))}
      </div>
      <div className="page-wide mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2 border-t px-6 py-6 font-mono text-xs text-muted-foreground/80">
        <p>ContextAnvil is open source under the MIT License.</p>
        <p>Python 3.11 or newer</p>
      </div>
    </footer>
  );
}
