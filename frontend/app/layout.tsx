import type { Metadata } from "next";
import type { ReactNode } from "react";
import { AppHeader } from "@/components/AppHeader";
import { AuthProvider } from "@/lib/auth-context";
import "./globals.css";

export const metadata: Metadata = {
  title: "NYVANTA — Legal Intelligence & Case Analysis Platform",
  description:
    "AI-powered Indian legal intelligence, source-grounded case analysis, and educational courtroom simulation platform.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="flex min-h-screen flex-col">
        <AuthProvider>
          <AppHeader />
          <main className="mx-auto w-full max-w-6xl flex-1 px-6 py-10">{children}</main>
          <footer className="border-t border-slate-200 bg-white">
            <div className="mx-auto max-w-6xl px-6 py-4 text-xs text-slate-500">
              NYVANTA is an educational legal intelligence platform. Outputs do not constitute legal advice.
            </div>
          </footer>
        </AuthProvider>
      </body>
    </html>
  );
}
