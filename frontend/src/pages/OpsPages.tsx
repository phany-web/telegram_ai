import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  DataState,
  MobileListCard,
  Modal,
  PageHeader,
  PaginationBar,
  StatusBadge,
  formatDate,
} from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { apiRequest } from "../services/api";
import type {
  AdminRole,
  AdminUser,
  Announcement,
  AuditLog,
  Paginated,
  SystemSetting,
} from "../types/admin";

export function AnnouncementsPage() {
  const { admin } = useAuth();
  const canEdit = admin?.role === "super_admin" || admin?.role === "admin";
  const [data, setData] = useState<Paginated<Announcement> | null>(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");

  const load = useCallback(() => {
    setLoading(true);
    apiRequest<Paginated<Announcement>>(`/admin/announcements?page=${page}&page_size=20`)
      .then((res) => {
        setData(res);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load announcements"))
      .finally(() => setLoading(false));
  }, [page]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    await apiRequest("/admin/announcements", { method: "POST", body: { title, content } });
    setTitle("");
    setContent("");
    setShowAdd(false);
    load();
  }

  async function cancelAnn(a: Announcement) {
    await apiRequest(`/admin/announcements/${a.id}/cancel`, { method: "POST" });
    load();
  }

  async function deleteAnn(a: Announcement) {
    if (!window.confirm(`Delete "${a.title}"?`)) return;
    await apiRequest(`/admin/announcements/${a.id}`, { method: "DELETE" });
    load();
  }

  return (
    <div>
      <PageHeader
        title="Announcements"
        subtitle="Create and manage broadcast announcements to Telegram users."
        actions={
          canEdit && (
            <button
              type="button"
              onClick={() => setShowAdd(true)}
              className="w-full rounded-xl bg-indigo-500 px-4 py-2.5 text-sm font-medium text-white shadow-md shadow-indigo-500/20 transition hover:bg-indigo-400 active:scale-[0.99] sm:w-auto sm:py-2"
            >
              New Announcement
            </button>
          )
        }
      />

      <DataState loading={loading} error={error} empty={data?.items.length === 0}>
        {/* Mobile card list */}
        <div className="space-y-3 md:hidden">
          {data?.items.map((a) => (
            <MobileListCard key={a.id}>
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0 font-semibold text-white">{a.title}</div>
                <StatusBadge value={a.status} />
              </div>
              <p className="mt-1.5 line-clamp-2 text-xs text-slate-400">{a.content}</p>
              <div className="mt-2.5 text-xs text-slate-500">
                Sent: {a.sent_count} · Failed: {a.failed_count} · {formatDate(a.created_at)}
              </div>
              {canEdit && (
                <div className="mt-3 flex gap-2 border-t border-slate-800/80 pt-3">
                  {a.status !== "cancelled" && a.status !== "sent" && (
                    <button
                      type="button"
                      onClick={() => cancelAnn(a)}
                      className="flex-1 rounded-xl border border-slate-700/80 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 transition active:scale-95"
                    >
                      Cancel
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => deleteAnn(a)}
                    className="flex-1 rounded-xl bg-rose-500/15 px-3 py-2 text-xs font-medium text-rose-300 transition active:scale-95"
                  >
                    Delete
                  </button>
                </div>
              )}
            </MobileListCard>
          ))}
        </div>

        {/* Desktop table */}
        <div className="hidden overflow-x-auto rounded-2xl border border-slate-800/80 bg-slate-900/70 md:block">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Title</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Sent / Failed</th>
                <th className="px-4 py-3">Created</th>
                {canEdit && <th className="px-4 py-3 text-right">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {data?.items.map((a) => (
                <tr key={a.id} className="hover:bg-slate-800/40">
                  <td className="px-4 py-3">
                    <div className="font-medium text-white">{a.title}</div>
                    <div className="max-w-md truncate text-xs text-slate-400">{a.content}</div>
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge value={a.status} />
                  </td>
                  <td className="px-4 py-3 text-slate-300">
                    {a.sent_count} / {a.failed_count}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-400">{formatDate(a.created_at)}</td>
                  {canEdit && (
                    <td className="px-4 py-3 text-right space-x-2">
                      {a.status !== "cancelled" && a.status !== "sent" && (
                        <button
                          type="button"
                          onClick={() => cancelAnn(a)}
                          className="rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200"
                        >
                          Cancel
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => deleteAnn(a)}
                        className="rounded-lg bg-rose-500/15 px-2.5 py-1 text-xs text-rose-300"
                      >
                        Delete
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {data && (
          <PaginationBar page={data.page} pageSize={data.page_size} total={data.total} onPageChange={setPage} />
        )}
      </DataState>

      {showAdd && (
        <Modal title="New Announcement" onClose={() => setShowAdd(false)}>
          <form onSubmit={handleCreate} className="space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Title</label>
              <input
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Message</label>
              <textarea
                required
                rows={4}
                value={content}
                onChange={(e) => setContent(e.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
              />
            </div>
            <div className="grid grid-cols-2 gap-2 pt-1 sm:flex sm:justify-end">
              <button
                type="button"
                onClick={() => setShowAdd(false)}
                className="rounded-xl border border-slate-700 px-3.5 py-2.5 text-sm text-slate-300 sm:py-2"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-xl bg-indigo-500 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-400 sm:py-2"
              >
                Create Draft
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}

export function AuditLogsPage() {
  const [data, setData] = useState<Paginated<AuditLog> | null>(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    apiRequest<Paginated<AuditLog>>(`/admin/audit-logs?page=${page}&page_size=25`)
      .then((res) => {
        setData(res);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load audit logs"))
      .finally(() => setLoading(false));
  }, [page]);

  return (
    <div>
      <PageHeader title="Audit Logs" subtitle="Immutable trail of administrator actions." />
      <DataState loading={loading} error={error} empty={data?.items.length === 0}>
        {/* Mobile card list */}
        <div className="space-y-3 md:hidden">
          {data?.items.map((log) => (
            <MobileListCard key={log.id}>
              <div className="flex items-start justify-between gap-2">
                <span className="font-mono text-xs font-semibold text-indigo-300">{log.action}</span>
                <span className="font-mono text-[11px] text-slate-400">
                  {log.resource_type}
                  {log.resource_id ? `#${log.resource_id}` : ""}
                </span>
              </div>
              <div className="mt-1.5 text-xs text-slate-300">{log.admin_email ?? "system"}</div>
              <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
                <span>{formatDate(log.created_at)}</span>
                <span className="font-mono">{log.ip_address ?? "—"}</span>
              </div>
            </MobileListCard>
          ))}
        </div>

        {/* Desktop table */}
        <div className="hidden overflow-x-auto rounded-2xl border border-slate-800/80 bg-slate-900/70 md:block">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Time</th>
                <th className="px-4 py-3">Admin</th>
                <th className="px-4 py-3">Action</th>
                <th className="px-4 py-3">Resource</th>
                <th className="px-4 py-3">IP</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {data?.items.map((log) => (
                <tr key={log.id} className="hover:bg-slate-800/40">
                  <td className="px-4 py-3 text-xs text-slate-400">{formatDate(log.created_at)}</td>
                  <td className="px-4 py-3 text-slate-200">{log.admin_email ?? "system"}</td>
                  <td className="px-4 py-3 font-mono text-xs text-indigo-300">{log.action}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">
                    {log.resource_type}
                    {log.resource_id ? `#${log.resource_id}` : ""}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-400">{log.ip_address ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {data && (
          <PaginationBar page={data.page} pageSize={data.page_size} total={data.total} onPageChange={setPage} />
        )}
      </DataState>
    </div>
  );
}

export function AdminsPage() {
  const [items, setItems] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<AdminRole>("support");

  const load = useCallback(() => {
    setLoading(true);
    apiRequest<AdminUser[]>("/admin/admins")
      .then((res) => {
        setItems(res);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load administrators"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    await apiRequest("/admin/admins", { method: "POST", body: { name, email, password, role } });
    setName("");
    setEmail("");
    setPassword("");
    setShowAdd(false);
    load();
  }

  async function toggleStatus(a: AdminUser) {
    const next = a.status === "active" ? "disabled" : "active";
    await apiRequest(`/admin/admins/${a.id}`, { method: "PATCH", body: { status: next } });
    load();
  }

  return (
    <div>
      <PageHeader
        title="Administrators"
        subtitle="Role-based access control (super_admin only)."
        actions={
          <button
            type="button"
            onClick={() => setShowAdd(true)}
            className="w-full rounded-xl bg-indigo-500 px-4 py-2.5 text-sm font-medium text-white shadow-md shadow-indigo-500/20 transition hover:bg-indigo-400 active:scale-[0.99] sm:w-auto sm:py-2"
          >
            Add Admin
          </button>
        }
      />

      <DataState loading={loading} error={error} empty={items.length === 0}>
        {/* Mobile card list */}
        <div className="space-y-3 md:hidden">
          {items.map((a) => (
            <MobileListCard key={a.id}>
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="truncate font-semibold text-white">{a.name}</div>
                  <div className="truncate text-xs text-slate-400">{a.email}</div>
                </div>
                <div className="flex shrink-0 items-center gap-1.5">
                  <StatusBadge value={a.role} />
                  <StatusBadge value={a.status} />
                </div>
              </div>
              <div className="mt-3 flex items-center justify-between border-t border-slate-800/80 pt-3 text-xs text-slate-400">
                <span>Login: {formatDate(a.last_login_at)}</span>
                <button
                  type="button"
                  onClick={() => toggleStatus(a)}
                  className="rounded-xl border border-slate-700/80 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition active:scale-95"
                >
                  {a.status === "active" ? "Disable" : "Enable"}
                </button>
              </div>
            </MobileListCard>
          ))}
        </div>

        {/* Desktop table */}
        <div className="hidden overflow-x-auto rounded-2xl border border-slate-800/80 bg-slate-900/70 md:block">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">Email</th>
                <th className="px-4 py-3">Role</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Last Login</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {items.map((a) => (
                <tr key={a.id} className="hover:bg-slate-800/40">
                  <td className="px-4 py-3 font-medium text-white">{a.name}</td>
                  <td className="px-4 py-3 text-slate-300">{a.email}</td>
                  <td className="px-4 py-3">
                    <StatusBadge value={a.role} />
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge value={a.status} />
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-400">{formatDate(a.last_login_at)}</td>
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => toggleStatus(a)}
                      className="rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200"
                    >
                      {a.status === "active" ? "Disable" : "Enable"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </DataState>

      {showAdd && (
        <Modal title="Add Administrator" onClose={() => setShowAdd(false)}>
          <form onSubmit={handleCreate} className="space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Name</label>
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Password (min 10 chars)
              </label>
              <input
                type="password"
                required
                minLength={10}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Role</label>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as AdminRole)}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
              >
                <option value="support">Support</option>
                <option value="admin">Admin</option>
                <option value="super_admin">Super Admin</option>
              </select>
            </div>
            <div className="grid grid-cols-2 gap-2 pt-1 sm:flex sm:justify-end">
              <button
                type="button"
                onClick={() => setShowAdd(false)}
                className="rounded-xl border border-slate-700 px-3.5 py-2.5 text-sm text-slate-300 sm:py-2"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-xl bg-indigo-500 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-400 sm:py-2"
              >
                Create Admin
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}

export function SettingsPage() {
  const { admin } = useAuth();
  const canEdit = admin?.role === "super_admin" || admin?.role === "admin";
  const [items, setItems] = useState<SystemSetting[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [keyInput, setKeyInput] = useState("");
  const [valInput, setValInput] = useState("");
  const [descInput, setDescInput] = useState("");

  const load = useCallback(() => {
    setLoading(true);
    apiRequest<SystemSetting[]>("/admin/settings")
      .then((res) => {
        setItems(res);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load settings"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    let parsed: unknown = valInput;
    try {
      parsed = JSON.parse(valInput);
    } catch {
      // treat as string
    }
    await apiRequest(`/admin/settings/${encodeURIComponent(keyInput.trim())}`, {
      method: "PUT",
      body: { setting_value: parsed, description: descInput || null },
    });
    setKeyInput("");
    setValInput("");
    setDescInput("");
    load();
  }

  return (
    <div>
      <PageHeader title="System Settings" subtitle="Rate limits, quotas, and runtime parameters." />

      {canEdit && (
        <form
          onSubmit={handleSave}
          className="mb-5 grid grid-cols-1 gap-3 rounded-2xl border border-slate-800/80 bg-slate-900/70 p-4 sm:mb-6 sm:grid-cols-4"
        >
          <input
            required
            placeholder="Key (e.g. user_rpm)"
            value={keyInput}
            onChange={(e) => setKeyInput(e.target.value)}
            className="rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:py-2 sm:text-sm"
          />
          <input
            required
            placeholder="JSON or value (e.g. 20)"
            value={valInput}
            onChange={(e) => setValInput(e.target.value)}
            className="rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:py-2 sm:text-sm"
          />
          <input
            placeholder="Description (optional)"
            value={descInput}
            onChange={(e) => setDescInput(e.target.value)}
            className="rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:py-2 sm:text-sm"
          />
          <button
            type="submit"
            className="rounded-xl bg-indigo-500 px-4 py-2.5 text-sm font-medium text-white shadow-md shadow-indigo-500/20 transition hover:bg-indigo-400 active:scale-[0.99] sm:py-2"
          >
            Save Setting
          </button>
        </form>
      )}

      <DataState loading={loading} error={error} empty={items.length === 0}>
        {/* Mobile card list */}
        <div className="space-y-3 md:hidden">
          {items.map((s) => (
            <MobileListCard key={s.id}>
              <div className="flex items-start justify-between gap-2">
                <span className="font-mono text-xs font-semibold text-indigo-300">{s.setting_key}</span>
                <span className="rounded-lg bg-slate-800 px-2 py-0.5 font-mono text-xs text-white">
                  {JSON.stringify(s.setting_value)}
                </span>
              </div>
              {s.description && <p className="mt-1.5 text-xs text-slate-400">{s.description}</p>}
              <div className="mt-2 text-[11px] text-slate-500">{formatDate(s.updated_at)}</div>
            </MobileListCard>
          ))}
        </div>

        {/* Desktop table */}
        <div className="hidden overflow-x-auto rounded-2xl border border-slate-800/80 bg-slate-900/70 md:block">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Key</th>
                <th className="px-4 py-3">Value</th>
                <th className="px-4 py-3">Description</th>
                <th className="px-4 py-3">Updated</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {items.map((s) => (
                <tr key={s.id} className="hover:bg-slate-800/40">
                  <td className="px-4 py-3 font-mono text-xs text-indigo-300">{s.setting_key}</td>
                  <td className="px-4 py-3 font-mono text-xs text-white">{JSON.stringify(s.setting_value)}</td>
                  <td className="px-4 py-3 text-slate-400">{s.description ?? "—"}</td>
                  <td className="px-4 py-3 text-xs text-slate-400">{formatDate(s.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </DataState>
    </div>
  );
}
