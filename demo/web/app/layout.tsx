import type { Metadata } from "next";
import { Geist, Geist_Mono, Newsreader } from "next/font/google";
import { Backdrop } from "@/components/backdrop";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { THEME_SCRIPT } from "@/components/theme-toggle";
import "./globals.css";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
// The italic half of the headlines (`accent-line` in globals.css).
const newsreader = Newsreader({
  variable: "--font-newsreader",
  subsets: ["latin"],
  style: "italic",
  weight: "400",
});
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"], preload: false });

export const metadata: Metadata = {
  title: { default: "ContextAnvil", template: "%s · ContextAnvil" },
  description:
    "An open-source Python library that fits chat history, documents and tools into a strict token budget, and tells you what it kept and why.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // The script below sets the theme class before React starts, hence the suppressed warning.
    <html
      lang="en"
      className={`dark ${geistSans.variable} ${newsreader.variable} ${geistMono.variable} antialiased`}
      suppressHydrationWarning
    >
      <body className="isolate flex min-h-dvh flex-col">
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
        <Backdrop />
        <a
          href="#main"
          className="sr-only z-100 rounded-md bg-primary px-3 py-2 text-primary-foreground focus:not-sr-only focus:absolute focus:top-2 focus:left-2"
        >
          Skip to content
        </a>
        <SiteHeader />
        <main id="main" className="flex-1 overflow-x-clip">
          {children}
        </main>
        <SiteFooter />
      </body>
    </html>
  );
}
