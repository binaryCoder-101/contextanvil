"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { GlidePill } from "./glide-pill";

const PAGES = [
  { href: "/playground", label: "Playground" },
  { href: "/benchmarks", label: "Benchmarks" },
  { href: "/how-it-works", label: "How it works" },
];

export function NavLinks() {
  const path = usePathname();
  return (
    <>
      {PAGES.map(({ href, label }) => (
        <Link
          key={href}
          href={href}
          aria-current={path === href ? "page" : undefined}
          className="rounded-full px-3 py-1.5 text-sm whitespace-nowrap text-muted-foreground transition-colors duration-300 hover:text-foreground aria-[current=page]:text-foreground sm:px-3.5"
        >
          {label}
        </Link>
      ))}
      <GlidePill chosen={path} className="rounded-full bg-foreground/8" />
    </>
  );
}
