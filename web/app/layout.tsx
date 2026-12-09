import type { Metadata, Viewport } from "next";
import { Inter } from "next/font/google";
import Link from "next/link";

import { Logo } from "@/components/Logo";
import { loadRoutes } from "@/lib/data";
import { date } from "@/lib/format";
import "./globals.css";

// Self-hosted at build time by next/font: no request to Google at runtime,
// and a size-adjusted fallback avoids layout shift while Inter loads.
const inter = Inter({ subsets: ["latin"], display: "swap", variable: "--font-inter" });

export const metadata: Metadata = {
  title: {
    default: "When2Fly: when should you book your flight in India?",
    template: "%s · When2Fly",
  },
  description:
    "How many days ahead to book, which airline is usually cheapest and how much you save, on 30 routes between India's 6 biggest cities. Based on about 300,000 airfares.",
};

export const viewport: Viewport = {
  themeColor: "#0B4F8A",
  width: "device-width",
  initialScale: 1,
};

export default async function RootLayout({ children }: LayoutProps<"/">) {
  const { meta } = await loadRoutes();

  return (
    <html lang="en-IN" className={inter.variable}>
      <body className="flex min-h-dvh flex-col">
        <header className="on-brand bg-brand text-white">
          <div className="mx-auto flex h-14 w-full max-w-120 items-center px-4">
            <Link href="/" className="-mx-1 flex items-center gap-2 rounded-sm px-1 py-1">
              <Logo size={28} />
              <span className="text-lg font-bold tracking-tight">When2Fly</span>
            </Link>
          </div>
        </header>

        <div className="flex-1">{children}</div>

        <footer className="mx-auto w-full max-w-120 px-4 pt-6 pb-8">
          <p className="border-t border-divider pt-4 text-xs leading-relaxed text-muted">
            Data: {meta.source}. Fares seen on {date(meta.scraped_on)} for travel between{" "}
            {date(meta.travel_dates.from)} and {date(meta.travel_dates.to)}. Advice describes
            those fares; today&apos;s prices will differ.
          </p>
        </footer>
      </body>
    </html>
  );
}
