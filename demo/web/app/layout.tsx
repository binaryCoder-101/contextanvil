import type { Metadata } from "next";
import { Archivo, Geist, Geist_Mono } from "next/font/google";
import { SiteHeader } from "@/components/site-header";
import { THEME_SCRIPT } from "@/components/theme-toggle";
import { GITHUB_URL } from "@/lib/links";
import "./globals.css";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const archivo = Archivo({ variable: "--font-archivo", subsets: ["latin"], axes: ["wdth"] });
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
      className={`dark ${geistSans.variable} ${geistMono.variable} ${archivo.variable} antialiased`}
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
        <footer className="border-t py-6 text-center text-sm text-muted-foreground">
          ContextAnvil is open source under the MIT License.{" "}
          <a href={GITHUB_URL} className="underline underline-offset-4 hover:text-foreground">
            Code on GitHub
          </a>
        </footer>
      </body>
    </html>
  );
}
