/**
 * The root layout wraps every page: fonts, theme, header and footer.
 *
 * next/font downloads the Google fonts at build time and serves them from
 * our own site, so visitors' browsers never contact Google.
 */
import type { Metadata } from "next";
import { Instrument_Serif, Inter, JetBrains_Mono } from "next/font/google";
import Link from "next/link";
import ThemeToggle from "@/components/ThemeToggle";
import "./globals.css";

const display = Instrument_Serif({ subsets: ["latin"], weight: "400", variable: "--font-display" });
const sans = Inter({ subsets: ["latin"], variable: "--font-sans" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono" });

export const metadata: Metadata = {
  title: "TELLTALE: explainable data integrity scanner",
  description: "Every dataset has a fingerprint. TELLTALE finds the ones that don't fit.",
};

/*
 * This tiny script runs before the page paints and sets the theme class, so
 * dark-mode visitors never see a flash of the light theme. It reads the saved
 * choice (if any) and otherwise follows the operating system setting.
 */
const themeScript = `(function(){try{var t=localStorage.getItem("telltale-theme");var d=t?t==="dark":window.matchMedia("(prefers-color-scheme: dark)").matches;if(d)document.documentElement.classList.add("dark")}catch(e){}})()`;

const NAV = [
  { href: "/#cases", label: "Case studies" },
  { href: "/methods/", label: "Methods Lab" },
  { href: "/how-it-works/", label: "How it works" },
  { href: "/scan/", label: "Scan your data" },
];

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // suppressHydrationWarning: the theme script changes <html>'s class before
    // React loads, which React would otherwise report as a mismatch.
    <html lang="en" className={`${display.variable} ${sans.variable} ${mono.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className="min-h-screen bg-bg text-ink">
        <header className="sticky top-0 z-30 border-b border-line bg-bg/85 backdrop-blur">
          <div className="mx-auto flex h-14 max-w-6xl items-center gap-6 px-4 sm:px-6">
            <Link href="/" className="flex items-center gap-2 font-mono text-sm font-semibold tracking-[0.2em]">
              <Mark />
              TELLTALE
            </Link>
            <nav className="hidden flex-1 items-center gap-5 text-sm text-muted md:flex">
              {NAV.map((n) => (
                <Link key={n.href} href={n.href} className="hover:text-ink">
                  {n.label}
                </Link>
              ))}
            </nav>
            <div className="ml-auto md:ml-0">
              <ThemeToggle />
            </div>
          </div>
          <nav className="flex gap-4 overflow-x-auto px-4 pb-2 text-sm text-muted md:hidden">
            {NAV.map((n) => (
              <Link key={n.href} href={n.href} className="whitespace-nowrap hover:text-ink">
                {n.label}
              </Link>
            ))}
          </nav>
        </header>
        <main>{children}</main>
        <footer className="mt-24 border-t border-line">
          <div className="mx-auto grid max-w-6xl gap-4 px-4 py-10 text-sm text-muted sm:px-6 md:grid-cols-3">
            <div>
              <div className="font-mono text-xs font-semibold tracking-[0.2em] text-ink">TELLTALE</div>
              <p className="mt-2">Built by Jeremiah Tambunan, UC San Diego data science.</p>
            </div>
            <p>
              Python engine (pandas, NumPy, SciPy, scikit-learn) exports JSON; this static Next.js + TypeScript + Tailwind
              site renders it with hand-built SVG charts.
            </p>
            <div className="md:text-right">
              <a className="underline decoration-line underline-offset-4 hover:text-ink" href="https://github.com/jerryjerryjerry3/TellTale">
                Source on GitHub
              </a>
              <p className="mt-2 text-xs text-faint">Findings describe statistical patterns, not wrongdoing.</p>
            </div>
          </div>
        </footer>
      </body>
    </html>
  );
}

/** Logo mark: a small bar chart where one bar doesn't fit. */
function Mark() {
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden>
      <rect x="1" y="4" width="3" height="13" rx="0.5" fill="currentColor" />
      <rect x="5.5" y="9" width="3" height="8" rx="0.5" fill="currentColor" opacity="0.7" />
      <rect x="10" y="11" width="3" height="6" rx="0.5" fill="currentColor" opacity="0.5" />
      <rect x="14.5" y="2" width="3" height="15" rx="0.5" fill="var(--c-tail)" />
    </svg>
  );
}
