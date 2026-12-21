import { useCallback, useEffect, useState, type FormEvent } from "react";
import { DataState, Modal, PageHeader, StatusBadge } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { apiRequest } from "../services/api";
import type { AIModel, AIProvider, ModelCategory, ModelType } from "../types/admin";

export function ModelsPage() {
  const { admin } = useAuth();
  const canEdit = admin?.role === "super_admin" || admin?.role === "admin";
  const [models, setModels] = useState<AIModel[]>([]);
  const [providers, setProviders] = useState<AIProvider[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [providerId, setProviderId] = useState<number>(0);
  const [identifier, setIdentifier] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [modelType, setModelType] = useState<ModelType>("text");
  const [category, setCategory] = useState<ModelCategory>("general");

  const load = useCallback(() => {
    setLoading(true);
    Promise.all([apiRequest<AIModel[]>("/admin/models"), apiRequest<AIProvider[]>("/admin/providers")])
      .then(([m, p]) => {
        setModels(m);
        setProviders(p);
        if (p.length && providerId === 0) setProviderId(p[0].id);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load models"))
      .finally(() => setLoading(false));
  }, [providerId]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    await apiRequest("/admin/models", {
      method: "POST",
      body: {
        provider_id: providerId,
        model_identifier: identifier,
        display_name: displayName || null,
        model_type: modelType,
        category,
        validate_remote: true,
      },
    });
    setIdentifier("");
    setDisplayName("");
    setShowAdd(false);
    load();
  }

  async function toggleEnabled(m: AIModel) {
    await apiRequest(`/admin/models/${m.id}`, { method: "PATCH", body: { is_enabled: !m.is_enabled } });
    load();
  }

  async function makeDefault(m: AIModel) {
    await apiRequest(`/admin/models/${m.id}`, { method: "PATCH", body: { is_default: true } });
    load();
  }

  async function removeModel(m: AIModel) {
    if (!window.confirm(`Delete model ${m.display_name}?`)) return;
    await apiRequest(`/admin/models/${m.id}`, { method: "DELETE" });
    load();
  }

  return (
    <div>
      <PageHeader
        title="AI Models"
        subtitle="Models are validated against the provider API before being added."
        actions={
          canEdit && (
            <button
              type="button"
              onClick={() => setShowAdd(true)}
              className="rounded-lg bg-indigo-500 px-3.5 py-2 text-sm font-medium text-white hover:bg-indigo-400"
            >
              Add Model
            </button>
          )
        }
      />

      <DataState loading={loading} error={error} empty={models.length === 0}>
        <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/60">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Model</th>
                <th className="px-4 py-3">Provider</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Status</th>
                {canEdit && <th className="px-4 py-3 text-right">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {models.map((m) => (
                <tr key={m.id} className="hover:bg-slate-800/40">
                  <td className="px-4 py-3">
                    <div className="font-medium text-white">
                      {m.display_name}{" "}
                      {m.is_default && (
                        <span className="ml-1 rounded bg-indigo-500/20 px-1.5 py-0.5 text-xs text-indigo-300">
                          default
                        </span>
                      )}
                    </div>
                    <div className="font-mono text-xs text-slate-400">{m.model_identifier}</div>
                  </td>
                  <td className="px-4 py-3 text-slate-300">{m.provider_name}</td>
                  <td className="px-4 py-3 uppercase text-slate-300">
                    {m.model_type} · {m.category}
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge value={m.is_enabled ? "active" : "disabled"} />
                  </td>
                  {canEdit && (
                    <td className="px-4 py-3 text-right space-x-2">
                      {!m.is_default && (
                        <button
                          type="button"
                          onClick={() => makeDefault(m)}
                          className="rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700"
                        >
                          Set Default
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => toggleEnabled(m)}
                        className="rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700"
                      >
                        {m.is_enabled ? "Disable" : "Enable"}
                      </button>
                      <button
                        type="button"
                        onClick={() => removeModel(m)}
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
      </DataState>

      {showAdd && (
        <Modal title="Add AI Model" onClose={() => setShowAdd(false)}>
          <form onSubmit={handleCreate} className="space-y-4">
            <div>
              <label className="mb-1 block text-xs text-slate-300">Provider</label>
              <select
                value={providerId}
                onChange={(e) => setProviderId(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              >
                {providers.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-300">Model Identifier</label>
              <input
                required
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="e.g. gemini-flash-latest"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-300">Display Name (optional)</label>
              <input
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs text-slate-300">Type</label>
                <select
                  value={modelType}
                  onChange={(e) => setModelType(e.target.value as ModelType)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                >
                  <option value="text">Text</option>
                  <option value="image">Image</option>
                  <option value="transcription">Transcription</option>
                  <option value="tts">TTS</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">Category</label>
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value as ModelCategory)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                >
                  <option value="general">General</option>
                  <option value="fast">Fast</option>
                  <option value="reasoning">Reasoning</option>
                  <option value="coding">Coding</option>
                  <option value="image">Image</option>
                  <option value="other">Other</option>
                </select>
              </div>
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
                Add Model
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
