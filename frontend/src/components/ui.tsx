import type { ReactNode } from "react";
import { Loader2, X } from "lucide-react";

const TONE_MAP: Record<string, string> = {
  active: "bg-emerald-500/15 text-emerald-300 ring-emerald-500/30",
  completed: "bg-emerald-500/15 text-emerald-300 ring-emerald-500/30",
  sent: "bg-emerald-500/15 text-emerald-300 ring-emerald-500/30",
  super_admin: "bg-indigo-500/15 text-indigo-300 ring-indigo-500/30",
  admin: "bg-sky-500/15 text-sky-300 ring-sky-500/30",
  support: "bg-slate-500/15 text-slate-300 ring-slate-500/30",
  processing: "bg-amber-500/15 text-amber-300 ring-amber-500/30",
  pending: "bg-amber-500/15 text-amber-300 ring-amber-500/30",
  scheduled: "bg-amber-500/15 text-amber-300 ring-amber-500/30",
  draft: "bg-slate-500/15 text-slate-300 ring-slate-500/30",
  inactive: "bg-slate-500/15 text-slate-300 ring-slate-500/30",
  disabled: "bg-slate-500/15 text-slate-300 ring-slate-500/30",
  cancelled: "bg-slate-500/15 text-slate-300 ring-slate-500/30",
  banned: "bg-rose-500/15 text-rose-300 ring-rose-500/30",
  error: "bg-rose-500/15 text-rose-300 ring-rose-500/30",
  failed: "bg-rose-500/15 text-rose-300 ring-rose-500/30",
};

export function StatusBadge({ value }: { value: string }) {
  const cls = TONE_MAP[value] ?? "bg-slate-500/15 text-slate-300 ring-slate-500/30";
  return (
    <span
      className={`inline-flex shrink-0 items-center rounded-full px-2.5 py-0.5 text-[11px] font-medium capitalize ring-1 ring-inset ${cls}`}
    >
      {value.replace("_", " ")}
    </span>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div
      className={`rounded-2xl border border-slate-800/80 bg-slate-900/75 p-4 shadow-lg shadow-black/20 backdrop-blur-sm sm:p-5 ${className}`}
    >
      {children}
    </div>
  );
}

export function MobileListCard({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div
      className={`rounded-2xl border border-slate-800/80 bg-slate-900/75 p-4 shadow-md shadow-black/20 ${className}`}
    >
      {children}
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-5 flex flex-col gap-3 sm:mb-6 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        <h1 className="text-xl font-semibold tracking-tight text-white sm:text-2xl">{title}</h1>
        {subtitle && <p className="mt-1 text-xs leading-relaxed text-slate-400 sm:text-sm">{subtitle}</p>}
      </div>
      {actions && <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto sm:justify-end">{actions}</div>}
    </div>
  );
}

export function DataState({
  loading,
  error,
  empty,
  emptyText = "No records found.",
  children,
}: {
  loading: boolean;
  error: string | null;
  empty?: boolean;
  emptyText?: string;
  children: ReactNode;
}) {
  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center gap-2.5 rounded-2xl border border-slate-800/80 bg-slate-900/50 py-14 text-sm text-slate-400">
        <Loader2 className="h-5 w-5 animate-spin text-indigo-400" />
        <span>Loading…</span>
      </div>
    );
  }
  if (error) {
    return (
      <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">
        {error}
      </div>
    );
  }
  if (empty) {
    return (
      <div className="flex items-center justify-center rounded-2xl border border-slate-800/80 bg-slate-900/50 px-4 py-14 text-center text-sm text-slate-400">
        {emptyText}
      </div>
    );
  }
  return <>{children}</>;
}

export function PaginationBar({
  page,
  pageSize,
  total,
  onPageChange,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (next: number) => void;
}) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  if (totalPages <= 1) return null;
  return (
    <div className="mt-4 flex flex-col gap-3 rounded-2xl border border-slate-800/80 bg-slate-900/60 px-4 py-3 text-xs text-slate-400 sm:flex-row sm:items-center sm:justify-between sm:text-sm">
      <span className="text-center sm:text-left">
        Page <strong className="text-slate-200">{page}</strong> of{" "}
        <strong className="text-slate-200">{totalPages}</strong> ({total} total)
      </span>
      <div className="grid grid-cols-2 gap-2 sm:flex">
        <button
          type="button"
          disabled={page <= 1}
          onClick={() => onPageChange(page - 1)}
          className="rounded-xl border border-slate-700/80 bg-slate-800/90 px-3.5 py-2 font-medium text-slate-200 transition hover:bg-slate-700 disabled:opacity-40 sm:py-1.5"
        >
          Previous
        </button>
        <button
          type="button"
          disabled={page >= totalPages}
          onClick={() => onPageChange(page + 1)}
          className="rounded-xl border border-slate-700/80 bg-slate-800/90 px-3.5 py-2 font-medium text-slate-200 transition hover:bg-slate-700 disabled:opacity-40 sm:py-1.5"
        >
          Next
        </button>
      </div>
    </div>
  );
}

export function Modal({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/75 p-0 backdrop-blur-xs sm:items-center sm:p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-t-3xl border border-slate-700/80 bg-slate-900 p-5 shadow-2xl sm:rounded-2xl sm:p-6">
        <div className="mx-auto mb-3 h-1 w-10 rounded-full bg-slate-700 sm:hidden" />
        <div className="mb-4 flex items-center justify-between gap-3">
          <h2 className="truncate text-base font-semibold text-white sm:text-lg">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="rounded-xl p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function formatDate(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString();
}
