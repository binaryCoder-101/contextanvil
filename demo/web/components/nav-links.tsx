"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { docUrl } from "@/lib/links";
import { GlidePill } from "./glide-pill";

const PAGES = [
  { href: "/playground", label: "Playground" },
  { href: "/benchmarks", label: "Benchmarks" },
  { href: "/how-it-works", label: "How it works" },
  { href: docUrl(), label: "Docs" },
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
          className="rounded-full px-2 py-1.5 text-sm whitespace-nowrap max-[23rem]:px-1.5 max-[23rem]:text-xs sm:max-[44rem]:px-1.5 sm:max-[44rem]:text-[13px] text-muted-foreground transition-colors duration-300 hover:text-foreground aria-[current=page]:text-foreground min-[50rem]:px-3 min-[60rem]:px-3.5"
        >
          {label}
        </Link>
      ))}
      <GlidePill chosen={path} className="rounded-full bg-foreground/8" />
    </>
  );
}
