"use client";

import { useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { useAuth } from "@/lib/auth-context";
import type { RoleName } from "@/lib/types";

interface ProtectedRouteProps {
  children: ReactNode;
  requiredRole?: RoleName;
}

export function ProtectedRoute({ children, requiredRole }: ProtectedRouteProps) {
  const { user, isLoading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!isLoading && !user) {
      router.replace("/login");
    }
  }, [isLoading, user, router]);

  if (isLoading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-8 text-sm text-slate-500 shadow-sm">
        Verifying session...
      </div>
    );
  }

  if (!user) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-8 text-sm text-slate-500 shadow-sm">
        Redirecting to sign in...
      </div>
    );
  }

  if (requiredRole && !user.roles.includes(requiredRole)) {
    return (
      <div
        role="alert"
        className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-rose-900 shadow-sm"
      >
        <h2 className="text-lg font-semibold">Access Denied (403)</h2>
        <p className="mt-1 text-sm">
          This area requires the <code className="font-semibold">{requiredRole}</code> role.
        </p>
      </div>
    );
  }

  return <>{children}</>;
}
