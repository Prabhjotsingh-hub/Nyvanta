import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "NYVANTA — Legal Intelligence & Case Analysis Platform",
  description:
    "AI-powered Indian legal intelligence, source-grounded case analysis, and educational courtroom simulation platform.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen flex flex-col">
        <header className="border-b border-slate-200 bg-brand-900 text-white">
          <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
            <div className="flex items-center gap-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-md bg-gold-500 text-sm font-bold text-brand-900">
                N
              </div>
              <div>
                <span className="text-base font-semibold tracking-wide">NYVANTA</span>
                <p className="text-xs text-slate-300">Phase 1 · Engineering Foundation</p>
              </div>
            </div>
            <span className="rounded-full border border-slate-600 px-3 py-1 text-xs text-slate-200">
              Education &amp; Research Only
            </span>
          </div>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 px-6 py-10">{children}</main>

        <footer className="border-t border-slate-200 bg-white">
          <div className="mx-auto max-w-6xl px-6 py-4 text-xs text-slate-500">
            NYVANTA is an educational legal intelligence platform. Outputs do not constitute legal advice.
          </div>
        </footer>
      </body>
    </html>
  );
}
