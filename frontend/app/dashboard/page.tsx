"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { apiClient, ApiClientError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

function DashboardContent() {
  const { user, accessToken, clearSession } = useAuth();
  const router = useRouter();
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  if (!user) {
    return null;
  }

  const handlePasswordChange = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setErrorMessage(null);

    if (newPassword.length < 12) {
      setErrorMessage("New password must be at least 12 characters long.");
      return;
    }
    if (!accessToken) {
      setErrorMessage("Active session token unavailable. Please sign in again.");
      return;
    }

    setSaving(true);
    try {
      await apiClient.changePassword(accessToken, {
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      // Server already cleared auth cookies and bumped token_version; navigate once with reason.
      router.replace("/login?reason=password_changed");
      clearSession();
    } catch (err) {
      setErrorMessage(
        err instanceof ApiClientError ? err.message : "Failed to update password."
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-widest text-gold-600">
          Authenticated Workspace
        </p>
        <h1 className="mt-1 text-2xl font-bold text-brand-900">Welcome, {user.full_name}</h1>
        <p className="mt-1 text-sm text-slate-600">{user.email}</p>

        <dl className="mt-5 grid gap-4 sm:grid-cols-2">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
            <dt className="text-xs font-medium uppercase text-slate-500">Assigned Roles</dt>
            <dd className="mt-2 flex flex-wrap gap-2">
              {user.roles.map((role) => (
                <span
                  key={role}
                  className="rounded-full bg-brand-100 px-2.5 py-0.5 text-xs font-semibold text-brand-900"
                >
                  {role}
                </span>
              ))}
            </dd>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
            <dt className="text-xs font-medium uppercase text-slate-500">
              Tenant Isolation Workspace ID
            </dt>
            <dd className="mt-2 break-all font-mono text-xs text-slate-700">{user.tenant_id}</dd>
          </div>
        </dl>

        <div className="mt-5 rounded-lg border border-slate-200 bg-slate-50 p-4">
          <h2 className="text-xs font-medium uppercase text-slate-500">Resolved Permissions</h2>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {user.permissions.map((perm) => (
              <code
                key={perm}
                className="rounded border border-slate-200 bg-white px-2 py-0.5 text-xs text-slate-700"
              >
                {perm}
              </code>
            ))}
          </div>
        </div>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold text-brand-900">Change Password</h2>
        <p className="mt-1 text-xs text-slate-500">
          Changing your password revokes all active access and refresh sessions immediately.
        </p>

        {errorMessage ? (
          <div
            role="alert"
            className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-800"
          >
            {errorMessage}
          </div>
        ) : null}

        <form onSubmit={(e) => void handlePasswordChange(e)} className="mt-4 max-w-md space-y-4">
          <div>
            <label htmlFor="current-password" className="block text-sm font-medium text-slate-700">
              Current password
            </label>
            <input
              id="current-password"
              type="password"
              autoComplete="current-password"
              required
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-700 focus:outline-none focus:ring-2 focus:ring-brand-100"
            />
          </div>
          <div>
            <label htmlFor="new-password" className="block text-sm font-medium text-slate-700">
              New password (minimum 12 characters)
            </label>
            <input
              id="new-password"
              type="password"
              autoComplete="new-password"
              required
              minLength={12}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-700 focus:outline-none focus:ring-2 focus:ring-brand-100"
            />
          </div>
          <button
            type="submit"
            disabled={saving}
            className="rounded-lg bg-brand-700 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-800 disabled:opacity-60"
          >
            {saving ? "Updating..." : "Update Password"}
          </button>
        </form>
      </section>
    </div>
  );
}

export default function DashboardPage() {
  return (
    <ProtectedRoute>
      <DashboardContent />
    </ProtectedRoute>
  );
}
