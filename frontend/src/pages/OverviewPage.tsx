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
        { label: "Total Users", value: stats.total_users, sub: `${stats.active_users_24h} active (24h)` },
        { label: "Conversations", value: stats.total_conversations, sub: `${stats.total_messages} messages` },
        { label: "AI Requests (24h)", value: stats.requests_24h, sub: `${stats.errors_24h} errors` },
        { label: "Estimated Cost", value: `$${Number(stats.total_cost_usd).toFixed(4)}`, sub: "All-time tracked" },
        { label: "Active Providers", value: stats.active_providers, sub: `${stats.enabled_models} enabled models` },
        { label: "Documents", value: stats.total_documents, sub: `${stats.total_images} generated images` },
        { label: "Banned Users", value: stats.banned_users, sub: "Moderated accounts" },
      ]
    : [];

  return (
    <div>
      <PageHeader title="Overview" subtitle="Live metrics across users, AI providers, and usage." />
      <DataState loading={loading} error={error}>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {cards.map((c) => (
            <Card key={c.label}>
              <div className="text-xs font-medium uppercase tracking-wider text-slate-400">{c.label}</div>
              <div className="mt-2 text-2xl font-semibold text-white">{c.value}</div>
              <div className="mt-1 text-xs text-slate-400">{c.sub}</div>
            </Card>
          ))}
        </div>
      </DataState>
    </div>
  );
}
