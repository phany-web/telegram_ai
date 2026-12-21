import { useCallback, useEffect, useState } from "react";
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
import type { ConversationAdmin, DocumentAdmin, ImageAdmin, MessageAdmin, Paginated } from "../types/admin";

export function ConversationsPage() {
  const { admin } = useAuth();
  const canEdit = admin?.role === "super_admin" || admin?.role === "admin";
  const [data, setData] = useState<Paginated<ConversationAdmin> | null>(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<ConversationAdmin | null>(null);
  const [messages, setMessages] = useState<MessageAdmin[]>([]);

  const load = useCallback(() => {
    setLoading(true);
    apiRequest<Paginated<ConversationAdmin>>(`/admin/conversations?page=${page}&page_size=20`)
      .then((res) => {
        setData(res);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load conversations"))
      .finally(() => setLoading(false));
  }, [page]);

  useEffect(() => {
    load();
  }, [load]);

  async function viewMessages(conv: ConversationAdmin) {
    setSelected(conv);
    const msgs = await apiRequest<MessageAdmin[]>(`/admin/conversations/${conv.id}/messages`);
    setMessages(msgs);
  }

  async function remove(conv: ConversationAdmin) {
    if (!window.confirm(`Delete conversation "${conv.title}"?`)) return;
    await apiRequest(`/admin/conversations/${conv.id}`, { method: "DELETE" });
    load();
  }

  return (
    <div>
      <PageHeader title="Conversations" subtitle="Inspect and moderate Telegram user conversations." />
      <DataState loading={loading} error={error} empty={data?.items.length === 0}>
        {/* Mobile card list */}
        <div className="space-y-3 md:hidden">
          {data?.items.map((c) => (
            <MobileListCard key={c.id}>
              <div className="font-semibold text-white">{c.title}</div>
              <div className="mt-1 text-xs text-slate-400">
                <span className="text-slate-300">{c.user_name}</span> · {c.model_name ?? "—"} ·{" "}
                {c.message_count} msgs
              </div>
              <div className="mt-1 text-xs text-slate-500">{formatDate(c.updated_at)}</div>
              <div className="mt-3 flex gap-2 border-t border-slate-800/80 pt-3">
                <button
                  type="button"
                  onClick={() => viewMessages(c)}
                  className="flex-1 rounded-xl border border-slate-700/80 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 transition active:scale-95"
                >
                  View Messages
                </button>
                {canEdit && (
                  <button
                    type="button"
                    onClick={() => remove(c)}
                    className="rounded-xl bg-rose-500/15 px-3 py-2 text-xs font-medium text-rose-300 transition active:scale-95"
                  >
                    Delete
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
                <th className="px-4 py-3">Title</th>
                <th className="px-4 py-3">User</th>
                <th className="px-4 py-3">Model</th>
                <th className="px-4 py-3">Messages</th>
                <th className="px-4 py-3">Updated</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {data?.items.map((c) => (
                <tr key={c.id} className="hover:bg-slate-800/40">
                  <td className="px-4 py-3 font-medium text-white">{c.title}</td>
                  <td className="px-4 py-3 text-slate-300">{c.user_name}</td>
                  <td className="px-4 py-3 text-slate-300">{c.model_name ?? "—"}</td>
                  <td className="px-4 py-3 text-slate-300">{c.message_count}</td>
                  <td className="px-4 py-3 text-xs text-slate-400">{formatDate(c.updated_at)}</td>
                  <td className="px-4 py-3 text-right space-x-2">
                    <button
                      type="button"
                      onClick={() => viewMessages(c)}
                      className="rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700"
                    >
                      View
                    </button>
                    {canEdit && (
                      <button
                        type="button"
                        onClick={() => remove(c)}
                        className="rounded-lg bg-rose-500/15 px-2.5 py-1 text-xs text-rose-300 hover:bg-rose-500/25"
                      >
                        Delete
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

      {selected && (
        <Modal title={selected.title} onClose={() => setSelected(null)}>
          <div className="space-y-3">
            {messages.length === 0 && <p className="text-sm text-slate-400">No messages.</p>}
            {messages.map((m) => (
              <div
                key={m.id}
                className={`rounded-xl p-3 text-sm ${
                  m.role === "user" ? "bg-slate-800 text-slate-100" : "bg-indigo-500/10 text-indigo-100"
                }`}
              >
                <div className="mb-1 text-[11px] font-semibold uppercase text-slate-400">{m.role}</div>
                <div className="whitespace-pre-wrap break-words">{m.content}</div>
              </div>
            ))}
          </div>
        </Modal>
      )}
    </div>
  );
}

export function ImagesPage() {
  const [data, setData] = useState<Paginated<ImageAdmin> | null>(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    apiRequest<Paginated<ImageAdmin>>(`/admin/images?page=${page}&page_size=20`)
      .then((res) => {
        setData(res);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load images"))
      .finally(() => setLoading(false));
  }, [page]);

  return (
    <div>
      <PageHeader title="Image Generations" subtitle="Audit generated image requests and statuses." />
      <DataState loading={loading} error={error} empty={data?.items.length === 0}>
        {/* Mobile card list */}
        <div className="space-y-3 md:hidden">
          {data?.items.map((img) => (
            <MobileListCard key={img.id}>
              <div className="flex items-start justify-between gap-2">
                <div className="line-clamp-2 text-sm font-medium text-white">{img.prompt}</div>
                <StatusBadge value={img.status} />
              </div>
              <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                <span className="font-mono text-slate-300">ID: {img.user_telegram_id ?? "—"}</span>
                <span>·</span>
                <span>{img.model_name ?? "—"}</span>
              </div>
              <div className="mt-1 text-xs text-slate-500">{formatDate(img.created_at)}</div>
            </MobileListCard>
          ))}
        </div>

        {/* Desktop table */}
        <div className="hidden overflow-x-auto rounded-2xl border border-slate-800/80 bg-slate-900/70 md:block">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Prompt</th>
                <th className="px-4 py-3">Telegram ID</th>
                <th className="px-4 py-3">Model</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Created</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {data?.items.map((img) => (
                <tr key={img.id} className="hover:bg-slate-800/40">
                  <td className="max-w-md truncate px-4 py-3 text-white" title={img.prompt}>
                    {img.prompt}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">{img.user_telegram_id ?? "—"}</td>
                  <td className="px-4 py-3 text-slate-300">{img.model_name ?? "—"}</td>
                  <td className="px-4 py-3">
                    <StatusBadge value={img.status} />
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-400">{formatDate(img.created_at)}</td>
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

export function DocumentsPage() {
  const { admin } = useAuth();
  const canEdit = admin?.role === "super_admin" || admin?.role === "admin";
  const [data, setData] = useState<Paginated<DocumentAdmin> | null>(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    apiRequest<Paginated<DocumentAdmin>>(`/admin/documents?page=${page}&page_size=20`)
      .then((res) => {
        setData(res);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load documents"))
      .finally(() => setLoading(false));
  }, [page]);

  useEffect(() => {
    load();
  }, [load]);

  async function remove(doc: DocumentAdmin) {
    if (!window.confirm(`Delete document "${doc.file_name}"?`)) return;
    await apiRequest(`/admin/documents/${doc.id}`, { method: "DELETE" });
    load();
  }

  return (
    <div>
      <PageHeader title="Documents" subtitle="Uploaded user documents (temp files are removed after extraction)." />
      <DataState loading={loading} error={error} empty={data?.items.length === 0}>
        {/* Mobile card list */}
        <div className="space-y-3 md:hidden">
          {data?.items.map((d) => (
            <MobileListCard key={d.id}>
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="truncate font-semibold text-white">{d.file_name}</div>
                  <div className="mt-0.5 text-xs text-slate-400">
                    <span className="uppercase text-slate-300">{d.file_type}</span> ·{" "}
                    {(d.file_size / 1024).toFixed(1)} KB · {d.chunk_count} chunks
                  </div>
                </div>
                <StatusBadge value={d.processing_status} />
              </div>
              {canEdit && (
                <div className="mt-3 flex justify-end border-t border-slate-800/80 pt-3">
                  <button
                    type="button"
                    onClick={() => remove(d)}
                    className="rounded-xl bg-rose-500/15 px-3 py-1.5 text-xs font-medium text-rose-300 transition active:scale-95"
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
                <th className="px-4 py-3">File</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Size</th>
                <th className="px-4 py-3">Chunks</th>
                <th className="px-4 py-3">Status</th>
                {canEdit && <th className="px-4 py-3 text-right">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {data?.items.map((d) => (
                <tr key={d.id} className="hover:bg-slate-800/40">
                  <td className="px-4 py-3 font-medium text-white">{d.file_name}</td>
                  <td className="px-4 py-3 uppercase text-slate-300">{d.file_type}</td>
                  <td className="px-4 py-3 text-slate-300">{(d.file_size / 1024).toFixed(1)} KB</td>
                  <td className="px-4 py-3 text-slate-300">{d.chunk_count}</td>
                  <td className="px-4 py-3">
                    <StatusBadge value={d.processing_status} />
                  </td>
                  {canEdit && (
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => remove(d)}
                        className="rounded-lg bg-rose-500/15 px-2.5 py-1 text-xs text-rose-300 hover:bg-rose-500/25"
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
    </div>
  );
}
