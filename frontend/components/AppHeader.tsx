"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useAuth } from "@/lib/auth-context";

export function AppHeader() {
  const { user, isLoading, logout } = useAuth();
  const router = useRouter();
  const [signingOut, setSigningOut] = useState(false);

  const handleLogout = async () => {
    setSigningOut(true);
    try {
      await logout();
      router.push("/login");
    } catch {
      // Server refused revocation (e.g. missing CSRF & expired JWT); keep user on page
      // rather than falsely pretending the server session was revoked.
      window.alert("Unable to revoke your session cleanly. Please refresh the page and try again.");
    } finally {
      setSigningOut(false);
    }
  };

  return (
    <header className="border-b border-slate-200 bg-brand-900 text-white">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
        <Link href="/" className="flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-gold-500 text-sm font-bold text-brand-900">
            N
          </div>
          <div>
            <span className="text-base font-semibold tracking-wide">NYVANTA</span>
            <p className="text-xs text-slate-300">Legal Intelligence Platform</p>
          </div>
        </Link>

        <nav className="flex items-center gap-3 text-sm" aria-label="Main Navigation">
          <Link href="/" className="rounded px-2.5 py-1 text-slate-200 hover:bg-brand-800 hover:text-white">
            Status
          </Link>

          {!isLoading && user ? (
            <>
              <Link
                href="/dashboard"
                className="rounded px-2.5 py-1 text-slate-200 hover:bg-brand-800 hover:text-white"
              >
                Dashboard
              </Link>
              {user.roles.includes("admin") ? (
                <Link
                  href="/admin"
                  className="rounded px-2.5 py-1 text-amber-300 hover:bg-brand-800 hover:text-amber-200"
                >
                  Admin
                </Link>
              ) : null}
              <span className="hidden rounded-full border border-slate-600 px-2.5 py-0.5 text-xs text-slate-200 sm:inline">
                {user.email}
              </span>
              <button
                type="button"
                onClick={() => void handleLogout()}
                disabled={signingOut}
                className="rounded-md border border-slate-500 px-3 py-1 text-xs font-medium text-white hover:bg-brand-800 disabled:opacity-60"
              >
                {signingOut ? "Signing out..." : "Sign Out"}
              </button>
            </>
          ) : !isLoading ? (
            <>
              <Link
                href="/login"
                className="rounded px-2.5 py-1 text-slate-200 hover:bg-brand-800 hover:text-white"
              >
                Sign In
              </Link>
              <Link
                href="/register"
                className="rounded-md bg-gold-500 px-3 py-1.5 text-xs font-semibold text-brand-900 hover:bg-gold-600 hover:text-white"
              >
                Create Account
              </Link>
            </>
          ) : null}
        </nav>
      </div>
    </header>
  );
}
