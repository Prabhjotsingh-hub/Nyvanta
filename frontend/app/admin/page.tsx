"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { apiClient, ApiClientError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import type { AuditEventResponse, RoleName, UserResponse } from "@/lib/types";

const ALL_ROLES: RoleName[] = ["student", "faculty", "researcher", "admin"];

function AdminConsoleContent() {
  const { user: currentUser, accessToken, refreshSession, clearSession } = useAuth();
  const router = useRouter();
  const [users, setUsers] = useState<UserResponse[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuditEventResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [updatingUserId, setUpdatingUserId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(
    async (tokenOverride?: string | null) => {
      const token = tokenOverride !== undefined ? tokenOverride : accessToken;
      if (!token) {
        return;
      }
      setLoading(true);
      setError(null);
      try {
        const [usersResp, auditResp] = await Promise.all([
          apiClient.adminListUsers(token, 50, 0),
          apiClient.adminListAuditEvents(token, 25, 0),
        ]);
        setUsers(usersResp.items);
        setAuditEvents(auditResp.items);
      } catch (err) {
        setError(err instanceof ApiClientError ? err.message : "Failed to load admin console.");
      } finally {
        setLoading(false);
      }
    },
    [accessToken]
  );

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleToggleRole = async (target: UserResponse, role: RoleName) => {
    if (!accessToken || updatingUserId !== null) {
      return;
    }
    const nextRoles = target.roles.includes(role)
      ? target.roles.filter((r) => r !== role)
      : [...target.roles, role];
    if (nextRoles.length === 0) {
      setError("A user must retain at least one role.");
      return;
    }

    setUpdatingUserId(target.id);
    setError(null);
    setNotice(null);
    try {
      const updated = await apiClient.adminUpdateRoles(accessToken, target.id, nextRoles);
      const isSelf = currentUser !== null && target.id === currentUser.id;
      if (isSelf) {
        if (!updated.roles.includes("admin")) {
          // Current admin removed their own admin role -> redirect cleanly & clear stale token
          router.replace("/login?reason=role_changed");
          clearSession();
          return;
        }
        // Refresh in-memory access JWT because server bumped token_version on self-role update;
        // useEffect reloads admin data automatically once accessToken updates.
        const freshToken = await refreshSession();
        if (!freshToken) {
          router.replace("/login?reason=role_changed");
          clearSession();
          return;
        }
        setNotice("Your roles were updated and your session token was refreshed.");
      } else {
        setNotice(`Updated roles for ${updated.email}.`);
        await loadData();
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to update roles.");
    } finally {
      setUpdatingUserId(null);
    }
  };

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-widest text-gold-600">
              Governance
            </p>
            <h1 className="mt-1 text-2xl font-bold text-brand-900">Administration Console</h1>
          </div>
          <button
            type="button"
            disabled={loading || updatingUserId !== null}
            onClick={() => void loadData()}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            Refresh
          </button>
        </div>

        {error ? (
          <div
            role="alert"
            className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-800"
          >
            {error}
          </div>
        ) : null}
        {notice ? (
          <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
            {notice}
          </div>
        ) : null}

        <div className="mt-6 overflow-x-auto">
          <h2 className="mb-3 text-sm font-semibold text-brand-900">Users &amp; RBAC Roles</h2>
          {loading ? (
            <p className="text-sm text-slate-500">Loading users...</p>
          ) : (
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2 font-semibold">User</th>
                  <th className="px-3 py-2 font-semibold">Status</th>
                  <th className="px-3 py-2 font-semibold">Roles</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {users.map((u) => {
                  const rowBusy = updatingUserId !== null;
                  return (
                    <tr key={u.id}>
                      <td className="px-3 py-2.5">
                        <div className="font-medium text-slate-900">{u.full_name}</div>
                        <div className="text-slate-500">{u.email}</div>
                      </td>
                      <td className="px-3 py-2.5">{u.is_active ? "Active" : "Inactive"}</td>
                      <td className="px-3 py-2.5">
                        <div className="flex flex-wrap gap-1.5">
                          {ALL_ROLES.map((role) => {
                            const active = u.roles.includes(role);
                            return (
                              <button
                                key={role}
                                type="button"
                                disabled={rowBusy}
                                onClick={() => void handleToggleRole(u, role)}
                                className={`rounded-full border px-2 py-0.5 text-[11px] font-medium disabled:cursor-not-allowed disabled:opacity-50 ${
                                  active
                                    ? "border-brand-700 bg-brand-700 text-white"
                                    : "border-slate-300 bg-white text-slate-600 hover:bg-slate-50"
                                }`}
                              >
                                {role}
                              </button>
                            );
                          })}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="mb-3 text-sm font-semibold text-brand-900">Recent Audit Events</h2>
        {loading ? (
          <p className="text-sm text-slate-500">Loading audit log...</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2 font-semibold">Timestamp (UTC)</th>
                  <th className="px-3 py-2 font-semibold">Action</th>
                  <th className="px-3 py-2 font-semibold">Outcome</th>
                  <th className="px-3 py-2 font-semibold">Resource</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {auditEvents.map((ev) => (
                  <tr key={ev.id}>
                    <td className="px-3 py-2 font-mono text-[11px] text-slate-600">
                      {new Date(ev.created_at).toISOString()}
                    </td>
                    <td className="px-3 py-2 font-medium text-slate-900">{ev.action}</td>
                    <td className="px-3 py-2">{ev.outcome}</td>
                    <td className="px-3 py-2 font-mono text-[11px] text-slate-600">
                      {ev.resource_type}
                      {ev.resource_id ? `:${ev.resource_id.slice(0, 8)}` : ""}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

export default function AdminPage() {
  return (
    <ProtectedRoute requiredRole="admin">
      <AdminConsoleContent />
    </ProtectedRoute>
  );
}
