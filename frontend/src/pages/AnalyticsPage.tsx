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
        <>
          {/* Mobile stacked breakdown */}
          <div className="space-y-2.5 sm:hidden">
            {rows.map((r) => (
              <div
                key={r.label}
                className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate font-semibold text-white">{r.label}</span>
                  <span className="shrink-0 font-mono text-emerald-300">
                    ${Number(r.estimated_cost).toFixed(4)}
                  </span>
                </div>
                <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-slate-400">
                  <span>{r.requests} req</span>
                  <span className="text-rose-300">{r.errors} err</span>
                  <span>{r.avg_latency_ms} ms</span>
                </div>
                <div className="mt-1 font-mono text-[11px] text-slate-500">
                  Tokens: {r.input_tokens.toLocaleString()} in / {r.output_tokens.toLocaleString()} out
                </div>
              </div>
            ))}
          </div>

          {/* Desktop table */}
          <div className="hidden overflow-x-auto sm:block">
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
        </>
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
            className="w-full rounded-xl border border-slate-700/80 bg-slate-900/90 px-3.5 py-2 text-base text-white focus:border-indigo-500 focus:outline-none sm:w-auto sm:py-1.5 sm:text-sm"
          >
            <option value={7}>Last 7 days</option>
            <option value={14}>Last 14 days</option>
            <option value={30}>Last 30 days</option>
          </select>
        }
      />

      <DataState loading={loading} error={error}>
        {data && (
          <div className="space-y-4 sm:space-y-6">
            <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
              <Card>
                <div className="text-[11px] uppercase text-slate-400">Requests</div>
                <div className="mt-1.5 text-xl font-semibold text-white sm:text-2xl">
                  {data.total_requests.toLocaleString()}
                </div>
              </Card>
              <Card>
                <div className="text-[11px] uppercase text-slate-400">Errors</div>
                <div className="mt-1.5 text-xl font-semibold text-rose-300 sm:text-2xl">
                  {data.total_errors.toLocaleString()}
                </div>
              </Card>
              <Card>
                <div className="text-[11px] uppercase text-slate-400">Tokens (in / out)</div>
                <div className="mt-1.5 truncate text-sm font-semibold text-white sm:text-lg">
                  {data.total_input_tokens.toLocaleString()} / {data.total_output_tokens.toLocaleString()}
                </div>
              </Card>
              <Card>
                <div className="text-[11px] uppercase text-slate-400">Estimated Cost</div>
                <div className="mt-1.5 text-xl font-semibold text-emerald-300 sm:text-2xl">
                  ${Number(data.total_cost_usd).toFixed(4)}
                </div>
              </Card>
            </div>

            <Card>
              <h2 className="mb-4 text-sm font-semibold text-white">Daily Requests</h2>
              {data.daily.length === 0 ? (
                <p className="text-sm text-slate-400">No requests in this period.</p>
              ) : (
                <div className="space-y-2.5">
                  {data.daily.map((d) => {
                    const pct = Math.max(4, Math.round((d.requests / maxDaily) * 100));
                    return (
                      <div key={d.day} className="flex items-center gap-2.5 text-xs sm:gap-3">
                        <span className="w-20 shrink-0 font-mono text-slate-400 sm:w-24">{d.day}</span>
                        <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-slate-800 sm:h-3">
                          <div
                            className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-sky-400"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                        <span className="w-12 shrink-0 text-right font-mono text-slate-300 sm:w-16">
                          {d.requests}
                        </span>
                      </div>
                    );
                  })}
                </div>
              )}
            </Card>

            <div className="grid grid-cols-1 gap-4 sm:gap-6 lg:grid-cols-2">
              <BreakdownTable title="By Request Type" rows={data.by_request_type} />
              <BreakdownTable title="By Model" rows={data.by_model} />
            </div>
          </div>
        )}
      </DataState>
    </div>
  );
}
