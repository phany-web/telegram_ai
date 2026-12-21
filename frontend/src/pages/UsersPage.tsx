import { useCallback, useEffect, useState } from "react";
import {
  DataState,
  MobileListCard,
  PageHeader,
  PaginationBar,
  StatusBadge,
  formatDate,
} from "../components/ui";
import { apiRequest } from "../services/api";
import type { Paginated, TelegramUser, UserStatus } from "../types/admin";

export function UsersPage() {
  const [data, setData] = useState<Paginated<TelegramUser> | null>(null);
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (q.trim()) params.set("q", q.trim());
    if (statusFilter) params.set("status", statusFilter);
    apiRequest<Paginated<TelegramUser>>(`/admin/users?${params}`)
      .then((res) => {
        setData(res);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load users"))
      .finally(() => setLoading(false));
  }, [page, q, statusFilter]);

  useEffect(() => {
    load();
  }, [load]);

  async function changeStatus(user: TelegramUser, next: UserStatus) {
    const reason = next === "banned" ? window.prompt("Ban reason (optional):") ?? undefined : undefined;
    await apiRequest(`/admin/users/${user.id}/status`, {
      method: "PATCH",
      body: { status: next, ban_reason: reason || null },
    });
    load();
  }

  return (
    <div>
      <PageHeader
        title="Telegram Users"
        subtitle="Search registered users and manage account status."
        actions={
          <div className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row">
            <input
              type="search"
              value={q}
              onChange={(e) => {
                setPage(1);
                setQ(e.target.value);
              }}
              placeholder="Search name, @user, or ID…"
              className="w-full rounded-xl border border-slate-700/80 bg-slate-900/90 px-3.5 py-2 text-base text-white placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none sm:w-56 sm:py-1.5 sm:text-sm"
            />
            <select
              value={statusFilter}
              onChange={(e) => {
                setPage(1);
                setStatusFilter(e.target.value);
              }}
              className="w-full rounded-xl border border-slate-700/80 bg-slate-900/90 px-3.5 py-2 text-base text-white focus:border-indigo-500 focus:outline-none sm:w-auto sm:py-1.5 sm:text-sm"
            >
              <option value="">All statuses</option>
              <option value="active">Active</option>
              <option value="inactive">Inactive</option>
              <option value="banned">Banned</option>
            </select>
          </div>
        }
      />

      <DataState loading={loading} error={error} empty={data?.items.length === 0}>
        {/* Mobile card list */}
        <div className="space-y-3 md:hidden">
          {data?.items.map((u) => (
            <MobileListCard key={u.id}>
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="truncate font-semibold text-white">
                    {[u.first_name, u.last_name].filter(Boolean).join(" ") || "—"}
                  </div>
                  <div className="truncate text-xs text-slate-400">
                    {u.username ? `@${u.username}` : "no username"} ·{" "}
                    <span className="font-mono">{u.telegram_id}</span>
                  </div>
                </div>
                <StatusBadge value={u.status} />
              </div>

              <div className="mt-3 flex items-center justify-between gap-2 border-t border-slate-800/80 pt-3 text-xs text-slate-400">
                <div>
                  <span className="uppercase text-slate-300">{u.language}</span> ·{" "}
                  {formatDate(u.last_active_at)}
                </div>
                {u.status !== "banned" ? (
                  <button
                    type="button"
                    onClick={() => changeStatus(u, "banned")}
                    className="rounded-xl bg-rose-500/15 px-3 py-1.5 text-xs font-medium text-rose-300 transition active:scale-95"
                  >
                    Ban
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => changeStatus(u, "active")}
                    className="rounded-xl bg-emerald-500/15 px-3 py-1.5 text-xs font-medium text-emerald-300 transition active:scale-95"
                  >
                    Unban
                  </button>
                )}
              </div>
            </MobileListCard>
          ))}
        </div>

        {/* Desktop table */}
        <div className="hidden overflow-x-auto rounded-2xl border border-slate-800/80 bg-slate-900/70 md:block">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">User</th>
                <th className="px-4 py-3">Telegram ID</th>
                <th className="px-4 py-3">Lang</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Last Active</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {data?.items.map((u) => (
                <tr key={u.id} className="hover:bg-slate-800/40">
                  <td className="px-4 py-3">
                    <div className="font-medium text-white">
                      {[u.first_name, u.last_name].filter(Boolean).join(" ") || "—"}
                    </div>
                    <div className="text-xs text-slate-400">{u.username ? `@${u.username}` : "no username"}</div>
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">{u.telegram_id}</td>
                  <td className="px-4 py-3 uppercase text-slate-300">{u.language}</td>
                  <td className="px-4 py-3">
                    <StatusBadge value={u.status} />
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-400">{formatDate(u.last_active_at)}</td>
                  <td className="px-4 py-3 text-right">
                    {u.status !== "banned" ? (
                      <button
                        type="button"
                        onClick={() => changeStatus(u, "banned")}
                        className="rounded-lg bg-rose-500/15 px-2.5 py-1 text-xs font-medium text-rose-300 hover:bg-rose-500/25"
                      >
                        Ban
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={() => changeStatus(u, "active")}
                        className="rounded-lg bg-emerald-500/15 px-2.5 py-1 text-xs font-medium text-emerald-300 hover:bg-emerald-500/25"
                      >
                        Unban
                      </button>
                    )}
                  </td>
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
