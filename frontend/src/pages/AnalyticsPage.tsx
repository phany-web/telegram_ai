import { useEffect, useState } from "react";
import { Card, DataState, PageHeader } from "../components/ui";
import { apiRequest } from "../services/api";
import type { AnalyticsResponse, BreakdownItem } from "../types/admin";

function BreakdownTable({ title, rows }: { title: string; rows: BreakdownItem[] }) {
  return (
    <Card>
      <h2 className="mb-3 text-sm font-semibold text-white">{title}</h2>
      {rows.length === 0 ? (
        <p className="text-sm text-slate-400">No usage recorded in this window.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 uppercase text-slate-400">
              <tr>
                <th className="py-2 pr-3">Name</th>
                <th className="py-2 pr-3">Requests</th>
                <th className="py-2 pr-3">Errors</th>
                <th className="py-2 pr-3">Tokens (in/out)</th>
                <th className="py-2 pr-3">Avg ms</th>
                <th className="py-2 text-right">Cost</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {rows.map((r) => (
                <tr key={r.label}>
                  <td className="py-2 pr-3 font-medium text-white">{r.label}</td>
                  <td className="py-2 pr-3 text-slate-300">{r.requests}</td>
                  <td className="py-2 pr-3 text-rose-300">{r.errors}</td>
                  <td className="py-2 pr-3 font-mono text-slate-400">
                    {r.input_tokens.toLocaleString()} / {r.output_tokens.toLocaleString()}
                  </td>
                  <td className="py-2 pr-3 text-slate-300">{r.avg_latency_ms}</td>
                  <td className="py-2 text-right font-mono text-emerald-300">
                    ${Number(r.estimated_cost).toFixed(4)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

export function AnalyticsPage() {
  const [days, setDays] = useState(14);
  const [data, setData] = useState<AnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    apiRequest<AnalyticsResponse>(`/admin/analytics?days=${days}`)
      .then((res) => {
        setData(res);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load analytics"))
      .finally(() => setLoading(false));
  }, [days]);

  const maxDaily = data ? Math.max(1, ...data.daily.map((d) => d.requests)) : 1;

  return (
    <div>
      <PageHeader
        title="Usage Analytics"
        subtitle="Token volume, latency, errors, and estimated AI spend."
        actions={
          <select
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm text-white"
          >
            <option value={7}>Last 7 days</option>
            <option value={14}>Last 14 days</option>
            <option value={30}>Last 30 days</option>
          </select>
        }
      />

      <DataState loading={loading} error={error}>
        {data && (
          <div className="space-y-6">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
              <Card>
                <div className="text-xs uppercase text-slate-400">Requests</div>
                <div className="mt-1 text-2xl font-semibold text-white">{data.total_requests}</div>
              </Card>
              <Card>
                <div className="text-xs uppercase text-slate-400">Errors</div>
                <div className="mt-1 text-2xl font-semibold text-rose-300">{data.total_errors}</div>
              </Card>
              <Card>
                <div className="text-xs uppercase text-slate-400">Tokens (in / out)</div>
                <div className="mt-1 text-lg font-semibold text-white">
                  {data.total_input_tokens.toLocaleString()} / {data.total_output_tokens.toLocaleString()}
                </div>
              </Card>
              <Card>
                <div className="text-xs uppercase text-slate-400">Estimated Cost</div>
                <div className="mt-1 text-2xl font-semibold text-emerald-300">
                  ${Number(data.total_cost_usd).toFixed(4)}
                </div>
              </Card>
            </div>

            <Card>
              <h2 className="mb-4 text-sm font-semibold text-white">Daily Requests</h2>
              {data.daily.length === 0 ? (
                <p className="text-sm text-slate-400">No requests in this period.</p>
              ) : (
                <div className="space-y-2">
                  {data.daily.map((d) => {
                    const pct = Math.max(4, Math.round((d.requests / maxDaily) * 100));
                    return (
                      <div key={d.day} className="flex items-center gap-3 text-xs">
                        <span className="w-24 font-mono text-slate-400">{d.day}</span>
                        <div className="h-3 flex-1 overflow-hidden rounded-full bg-slate-800">
                          <div className="h-full rounded-full bg-indigo-500" style={{ width: `${pct}%` }} />
                        </div>
                        <span className="w-16 text-right font-mono text-slate-300">{d.requests}</span>
                      </div>
                    );
                  })}
                </div>
              )}
            </Card>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <BreakdownTable title="By Request Type" rows={data.by_request_type} />
              <BreakdownTable title="By Model" rows={data.by_model} />
            </div>
          </div>
        )}
      </DataState>
    </div>
  );
}
