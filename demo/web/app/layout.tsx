import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { Logo } from "@/components/logo";
import { PageEffects } from "@/components/page-effects";
import { SiteHeader } from "@/components/site-header";
import { THEME_SCRIPT } from "@/components/theme-toggle";
import { GITHUB_URL } from "@/lib/links";
import "./globals.css";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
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
      className={`dark ${geistSans.variable} ${geistMono.variable} antialiased`}
      suppressHydrationWarning
    >
      <body className="flex min-h-dvh flex-col">
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
        <a
          href="#main"
          className="sr-only z-100 rounded-md bg-primary px-3 py-2 text-primary-foreground focus:not-sr-only focus:absolute focus:top-2 focus:left-2"
        >
          Skip to content
        </a>
        <SiteHeader />
        <main id="main" className="flex-1">
          {children}
        </main>
        <footer className="mx-auto flex w-full max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-6 py-10 text-sm text-muted-foreground">
          <p className="flex items-center gap-2">
            <Logo className="h-3 w-5" /> ContextAnvil is open source under the MIT License.
          </p>
          <a
            href={GITHUB_URL}
            className="underline-offset-4 transition-colors hover:text-foreground hover:underline sm:ml-auto"
          >
            Code on GitHub
          </a>
        </footer>
        <PageEffects />
      </body>
    </html>
  );
}
