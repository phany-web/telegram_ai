import { useEffect, useState } from "react";
import { Card, DataState, PageHeader } from "../components/ui";
import { apiRequest } from "../services/api";
import type { OverviewStats } from "../types/admin";

export function OverviewPage() {
  const [stats, setStats] = useState<OverviewStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<OverviewStats>("/admin/overview")
      .then(setStats)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load overview"))
      .finally(() => setLoading(false));
  }, []);

  const cards = stats
    ? [
        {
          label: "Total Users",
          value: stats.total_users.toLocaleString(),
          sub: `${stats.active_users_24h} active (24h)`,
          accent: "text-white",
        },
        {
          label: "Conversations",
          value: stats.total_conversations.toLocaleString(),
          sub: `${stats.total_messages.toLocaleString()} messages`,
          accent: "text-indigo-300",
        },
        {
          label: "AI Requests (24h)",
          value: stats.requests_24h.toLocaleString(),
          sub: `${stats.errors_24h} errors`,
          accent: "text-sky-300",
        },
        {
          label: "Estimated Cost",
          value: `$${Number(stats.total_cost_usd).toFixed(4)}`,
          sub: "All-time tracked",
          accent: "text-emerald-300",
        },
        {
          label: "Active Providers",
          value: stats.active_providers,
          sub: `${stats.enabled_models} enabled models`,
          accent: "text-white",
        },
        {
          label: "Documents",
          value: stats.total_documents.toLocaleString(),
          sub: `${stats.total_images.toLocaleString()} generated images`,
          accent: "text-white",
        },
        {
          label: "Banned Users",
          value: stats.banned_users,
          sub: "Moderated accounts",
          accent: stats.banned_users > 0 ? "text-rose-300" : "text-white",
        },
      ]
    : [];

  return (
    <div>
      <PageHeader title="Overview" subtitle="Live metrics across users, AI providers, and usage." />
      <DataState loading={loading} error={error}>
        <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
          {cards.map((c) => (
            <Card key={c.label} className="flex flex-col justify-between">
              <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
                {c.label}
              </div>
              <div className={`mt-2 truncate text-xl font-semibold sm:text-2xl ${c.accent}`}>
                {c.value}
              </div>
              <div className="mt-1 truncate text-xs text-slate-400">{c.sub}</div>
            </Card>
          ))}
        </div>
      </DataState>
    </div>
  );
}
