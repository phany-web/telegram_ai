import { useCallback, useEffect, useState, type FormEvent } from "react";
import { DataState, MobileListCard, Modal, PageHeader, StatusBadge } from "../components/ui";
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
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [discovered, setDiscovered] = useState<
    Array<{ identifier: string; display_name: string; suggested_type: ModelType }>
  >([]);
  const [discovering, setDiscovering] = useState(false);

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

  async function handleDiscover() {
    if (!providerId) return;
    setDiscovering(true);
    setFormError(null);
    try {
      const list = await apiRequest<
        Array<{ identifier: string; display_name: string; suggested_type: ModelType }>
      >(`/admin/providers/${providerId}/discover`);
      setDiscovered(list);
      if (list.length === 0) {
        setFormError("No models returned by this provider.");
      }
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Failed to load models from provider");
    } finally {
      setDiscovering(false);
    }
  }

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setFormError(null);
    setSubmitting(true);
    try {
      await apiRequest("/admin/models", {
        method: "POST",
        body: {
          provider_id: providerId,
          model_identifier: identifier.trim(),
          display_name: displayName.trim() || null,
          model_type: modelType,
          category,
          validate_remote: true,
        },
      });
      setIdentifier("");
      setDisplayName("");
      setDiscovered([]);
      setShowAdd(false);
      load();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Failed to add model");
    } finally {
      setSubmitting(false);
    }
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
              className="w-full rounded-xl bg-indigo-500 px-4 py-2.5 text-sm font-medium text-white shadow-md shadow-indigo-500/20 transition hover:bg-indigo-400 active:scale-[0.99] sm:w-auto sm:py-2"
            >
              Add Model
            </button>
          )
        }
      />

      <DataState loading={loading} error={error} empty={models.length === 0}>
        {/* Mobile card list */}
        <div className="space-y-3 md:hidden">
          {models.map((m) => (
            <MobileListCard key={m.id}>
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-1.5 font-semibold text-white">
                    <span className="truncate">{m.display_name}</span>
                    {m.is_default && (
                      <span className="rounded-md bg-indigo-500/20 px-1.5 py-0.5 text-[11px] font-medium text-indigo-300">
                        default
                      </span>
                    )}
                  </div>
                  <div className="mt-0.5 truncate font-mono text-xs text-slate-400">
                    {m.model_identifier}
                  </div>
                </div>
                <StatusBadge value={m.is_enabled ? "active" : "disabled"} />
              </div>

              <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                <span className="rounded-md bg-slate-800/90 px-2 py-0.5 text-slate-300">
                  {m.provider_name}
                </span>
                <span className="uppercase">
                  {m.model_type} · {m.category}
                </span>
              </div>

              {canEdit && (
                <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-800/80 pt-3">
                  {!m.is_default && (
                    <button
                      type="button"
                      onClick={() => makeDefault(m)}
                      className="flex-1 rounded-xl border border-slate-700/80 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 transition active:scale-95"
                    >
                      Set Default
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => toggleEnabled(m)}
                    className="flex-1 rounded-xl border border-slate-700/80 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 transition active:scale-95"
                  >
                    {m.is_enabled ? "Disable" : "Enable"}
                  </button>
                  <button
                    type="button"
                    onClick={() => removeModel(m)}
                    className="rounded-xl bg-rose-500/15 px-3 py-2 text-xs font-medium text-rose-300 transition active:scale-95"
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
        <Modal
          title="Add AI Model"
          onClose={() => {
            setShowAdd(false);
            setFormError(null);
          }}
        >
          <form onSubmit={handleCreate} className="space-y-4">
            {formError && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200">
                {formError}
              </div>
            )}
            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <label className="block text-xs font-medium text-slate-300">Provider</label>
                <button
                  type="button"
                  onClick={handleDiscover}
                  disabled={discovering || !providerId}
                  className="text-xs font-medium text-indigo-400 hover:text-indigo-300 disabled:opacity-50"
                >
                  {discovering ? "Loading models..." : "Load available models"}
                </button>
              </div>
              <select
                value={providerId}
                onChange={(e) => {
                  setProviderId(Number(e.target.value));
                  setDiscovered([]);
                }}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
              >
                {providers.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.provider_type})
                  </option>
                ))}
              </select>
            </div>
            {discovered.length > 0 && (
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Pick from provider models
                </label>
                <select
                  value=""
                  onChange={(e) => {
                    const picked = discovered.find((d) => d.identifier === e.target.value);
                    if (picked) {
                      setIdentifier(picked.identifier);
                      if (!displayName) setDisplayName(picked.display_name);
                      setModelType(picked.suggested_type);
                    }
                  }}
                  className="w-full rounded-xl border border-indigo-500/40 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
                >
                  <option value="">-- Select a valid model ID ({discovered.length} found) --</option>
                  {discovered.map((d) => (
                    <option key={d.identifier} value={d.identifier}>
                      {d.identifier} ({d.suggested_type})
                    </option>
                  ))}
                </select>
              </div>
            )}
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Model Identifier (real API ID)
              </label>
              <input
                required
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="e.g. gemini-2.5-flash or gpt-4o-mini"
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Display Name (shown to users in Telegram)
              </label>
              <input
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="e.g. Think AI"
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
              />
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">Type</label>
                <select
                  value={modelType}
                  onChange={(e) => setModelType(e.target.value as ModelType)}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
                >
                  <option value="text">Text</option>
                  <option value="image">Image</option>
                  <option value="transcription">Transcription</option>
                  <option value="tts">TTS</option>
                </select>
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">Category</label>
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value as ModelCategory)}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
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
                disabled={submitting}
                className="rounded-xl bg-indigo-500 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-400 disabled:opacity-50 sm:py-2"
              >
                {submitting ? "Adding..." : "Add Model"}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
