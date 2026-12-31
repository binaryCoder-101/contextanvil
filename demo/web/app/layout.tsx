import type { Metadata } from "next";
import { Geist, Geist_Mono, Newsreader } from "next/font/google";
import { Backdrop } from "@/components/backdrop";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { THEME_SCRIPT } from "@/components/theme-toggle";
import { getStars } from "@/lib/stars";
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
  metadataBase: new URL("https://contextanvil.vercel.app"), // previews need full addresses
  title: { default: "ContextAnvil", template: "%s · ContextAnvil" },
  description:
    "An open-source Python library that fits chat history, documents and tools into a strict token budget, and tells you what it kept and why.",
  // The card that X, Slack and others show for a link. Each page adds its own title and description.
  openGraph: {
    type: "website",
    siteName: "ContextAnvil",
    images: [
      {
        url: "/data/social.png", // copied from docs/assets by scripts/copy-data.mjs
        width: 1280,
        height: 640,
        alt: "ContextAnvil: your context, hammered to fit",
      },
    ],
  },
  twitter: { card: "summary_large_image" },
  // Proves to Google Search Console who owns the site. Google checks again later, so it has to stay.
  verification: { google: "ciE3UQrFyUWj7cf2Fwm2VW2KKe_dDIYssinLZJMEIyY" },
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const stars = await getStars();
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
        <SiteHeader stars={stars} />
        <main id="main" className="flex-1 overflow-x-clip">
          {children}
        </main>
        <SiteFooter />
      </body>
    </html>
  );
}
