import { useCallback, useEffect, useState, type FormEvent } from "react";
import { DataState, Modal, PageHeader, StatusBadge, formatDate } from "../components/ui";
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
    await apiRequest("/admin/providers", {
      method: "POST",
      body: { name, provider_type: providerType, api_key: apiKey, base_url: baseUrl || null },
    });
    setName("");
    setApiKey("");
    setBaseUrl("");
    setShowAdd(false);
    load();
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
              className="rounded-lg bg-indigo-500 px-3.5 py-2 text-sm font-medium text-white hover:bg-indigo-400"
            >
              Add Provider
            </button>
          )
        }
      />

      {notice && (
        <div className="mb-4 rounded-lg border border-indigo-500/30 bg-indigo-500/10 px-4 py-2.5 text-sm text-indigo-200">
          {notice}
        </div>
      )}

      <DataState loading={loading} error={error} empty={items.length === 0}>
        <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/60">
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
        <Modal title="Add AI Provider" onClose={() => setShowAdd(false)}>
          <form onSubmit={handleCreate} className="space-y-4">
            <div>
              <label className="mb-1 block text-xs text-slate-300">Name</label>
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-300">Provider Type</label>
              <select
                value={providerType}
                onChange={(e) => setProviderType(e.target.value as ProviderType)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              >
                <option value="gemini">Google Gemini</option>
                <option value="openai">OpenAI</option>
                <option value="openrouter">OpenRouter</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-300">API Key</label>
              <input
                type="password"
                required
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-300">Base URL (optional)</label>
              <input
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowAdd(false)}
                className="rounded-lg border border-slate-700 px-3 py-2 text-sm text-slate-300"
              >
                Cancel
              </button>
              <button type="submit" className="rounded-lg bg-indigo-500 px-4 py-2 text-sm font-medium text-white">
                Save Provider
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
