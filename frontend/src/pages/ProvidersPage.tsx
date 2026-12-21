import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  DataState,
  MobileListCard,
  Modal,
  PageHeader,
  StatusBadge,
  formatDate,
} from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { apiRequest } from "../services/api";
import type { AIProvider, ProviderType } from "../types/admin";

export function ProvidersPage() {
  const { admin } = useAuth();
  const canEdit = admin?.role === "super_admin" || admin?.role === "admin";
  const [items, setItems] = useState<AIProvider[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [name, setName] = useState("");
  const [providerType, setProviderType] = useState<ProviderType>("gemini");
  const [apiKey, setApiKey] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    apiRequest<AIProvider[]>("/admin/providers")
      .then((res) => {
        setItems(res);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load providers"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setFormError(null);
    setSubmitting(true);
    try {
      await apiRequest("/admin/providers", {
        method: "POST",
        body: { name: name.trim(), provider_type: providerType, api_key: apiKey.trim(), base_url: baseUrl.trim() || null },
      });
      setName("");
      setApiKey("");
      setBaseUrl("");
      setShowAdd(false);
      load();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Failed to save provider");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleTest(p: AIProvider) {
    setNotice(null);
    const res = await apiRequest<{ ok: boolean; error: string | null }>(`/admin/providers/${p.id}/test`, {
      method: "POST",
    });
    setNotice(res.ok ? `${p.name}: healthy` : `${p.name}: ${res.error ?? "failed"}`);
    load();
  }

  async function toggleStatus(p: AIProvider) {
    const next = p.status === "active" ? "disabled" : "active";
    await apiRequest(`/admin/providers/${p.id}`, { method: "PATCH", body: { status: next } });
    load();
  }

  return (
    <div>
      <PageHeader
        title="AI Providers"
        subtitle="Encrypted API keys are never returned to the browser."
        actions={
          canEdit && (
            <button
              type="button"
              onClick={() => setShowAdd(true)}
              className="w-full rounded-xl bg-indigo-500 px-4 py-2.5 text-sm font-medium text-white shadow-md shadow-indigo-500/20 transition hover:bg-indigo-400 active:scale-[0.99] sm:w-auto sm:py-2"
            >
              Add Provider
            </button>
          )
        }
      />

      {notice && (
        <div className="mb-4 rounded-xl border border-indigo-500/30 bg-indigo-500/10 px-4 py-2.5 text-sm text-indigo-200">
          {notice}
        </div>
      )}

      <DataState loading={loading} error={error} empty={items.length === 0}>
        {/* Mobile card list */}
        <div className="space-y-3 md:hidden">
          {items.map((p) => (
            <MobileListCard key={p.id}>
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="truncate font-semibold text-white">{p.name}</div>
                  <div className="mt-0.5 text-xs text-slate-400">
                    <span className="uppercase text-slate-300">{p.provider_type}</span> ·{" "}
                    <span className="font-mono">{p.api_key_hint}</span>
                  </div>
                </div>
                <StatusBadge value={p.status} />
              </div>

              {p.last_error && (
                <div className="mt-2 rounded-lg bg-rose-500/10 px-2.5 py-1.5 text-xs text-rose-300 break-words">
                  {p.last_error}
                </div>
              )}

              <div className="mt-3 text-xs text-slate-400">
                Last check: {formatDate(p.last_health_check_at)}
              </div>

              {canEdit && (
                <div className="mt-3 grid grid-cols-2 gap-2 border-t border-slate-800/80 pt-3">
                  <button
                    type="button"
                    onClick={() => handleTest(p)}
                    className="rounded-xl border border-slate-700/80 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 transition active:scale-95"
                  >
                    Test
                  </button>
                  <button
                    type="button"
                    onClick={() => toggleStatus(p)}
                    className="rounded-xl border border-slate-700/80 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 transition active:scale-95"
                  >
                    {p.status === "active" ? "Disable" : "Enable"}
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
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Key Hint</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Last Check</th>
                {canEdit && <th className="px-4 py-3 text-right">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {items.map((p) => (
                <tr key={p.id} className="hover:bg-slate-800/40">
                  <td className="px-4 py-3 font-medium text-white">
                    {p.name}
                    {p.last_error && <div className="text-xs text-rose-400">{p.last_error}</div>}
                  </td>
                  <td className="px-4 py-3 uppercase text-slate-300">{p.provider_type}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-400">{p.api_key_hint}</td>
                  <td className="px-4 py-3">
                    <StatusBadge value={p.status} />
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-400">{formatDate(p.last_health_check_at)}</td>
                  {canEdit && (
                    <td className="px-4 py-3 text-right space-x-2">
                      <button
                        type="button"
                        onClick={() => handleTest(p)}
                        className="rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700"
                      >
                        Test
                      </button>
                      <button
                        type="button"
                        onClick={() => toggleStatus(p)}
                        className="rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700"
                      >
                        {p.status === "active" ? "Disable" : "Enable"}
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </DataState>

      {showAdd && (
        <Modal
          title="Add AI Provider"
          onClose={() => {
            setShowAdd(false);
            setFormError(null);
          }}
        >
          <form onSubmit={handleCreate} autoComplete="off" className="space-y-4">
            {formError && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200">
                {formError}
              </div>
            )}
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Name</label>
              <input
                required
                name="provider_name"
                autoComplete="off"
                placeholder="e.g. Google Gemini"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Provider Type</label>
              <select
                value={providerType}
                onChange={(e) => setProviderType(e.target.value as ProviderType)}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
              >
                <option value="gemini">Google Gemini</option>
                <option value="openai">OpenAI</option>
                <option value="openrouter">OpenRouter</option>
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">API Key</label>
              <input
                type="password"
                required
                name="provider_api_key"
                autoComplete="new-password"
                placeholder="Paste your provider API key"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Base URL (optional)</label>
              <input
                name="provider_base_url"
                autoComplete="off"
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
              />
            </div>
            <div className="grid grid-cols-2 gap-2 pt-1 sm:flex sm:justify-end">
              <button
                type="button"
                onClick={() => {
                  setShowAdd(false);
                  setFormError(null);
                }}
                className="rounded-xl border border-slate-700 px-3.5 py-2.5 text-sm text-slate-300 sm:py-2"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="rounded-xl bg-indigo-500 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-400 disabled:opacity-50 sm:py-2"
              >
                {submitting ? "Saving..." : "Save Provider"}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
