import { useState, type ReactNode } from "react";
import {
  BarChart3,
  Bot,
  Cpu,
  FileText,
  Image,
  LayoutDashboard,
  LogOut,
  Megaphone,
  Menu,
  MessageSquare,
  ScrollText,
  Settings,
  Shield,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { StatusBadge } from "../components/ui";

export type NavPage =
  | "overview"
  | "users"
  | "providers"
  | "models"
  | "conversations"
  | "images"
  | "documents"
  | "analytics"
  | "announcements"
  | "audit"
  | "admins"
  | "settings";

interface NavItem {
  id: NavPage;
  label: string;
  shortLabel?: string;
  icon: typeof LayoutDashboard;
  superAdminOnly?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { id: "overview", label: "Overview", shortLabel: "Home", icon: LayoutDashboard },
  { id: "users", label: "Users", icon: Users },
  { id: "providers", label: "AI Providers", shortLabel: "Providers", icon: Bot },
  { id: "models", label: "AI Models", shortLabel: "Models", icon: Cpu },
  { id: "conversations", label: "Conversations", shortLabel: "Chats", icon: MessageSquare },
  { id: "images", label: "Images", icon: Image },
  { id: "documents", label: "Documents", icon: FileText },
  { id: "analytics", label: "Analytics", icon: BarChart3 },
  { id: "announcements", label: "Announcements", icon: Megaphone },
  { id: "audit", label: "Audit Logs", icon: ScrollText },
  { id: "admins", label: "Administrators", icon: Shield, superAdminOnly: true },
  { id: "settings", label: "Settings", icon: Settings },
];

const MOBILE_TAB_IDS: NavPage[] = ["overview", "users", "providers", "models"];

export function AdminLayout({
  page,
  onNavigate,
  children,
}: {
  page: NavPage;
  onNavigate: (next: NavPage) => void;
  children: ReactNode;
}) {
  const { admin, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  const visibleItems = NAV_ITEMS.filter(
    (item) => !item.superAdminOnly || admin?.role === "super_admin"
  );
  const currentItem = visibleItems.find((item) => item.id === page) ?? visibleItems[0];
  const mobileTabs = visibleItems.filter((item) => MOBILE_TAB_IDS.includes(item.id));

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-slate-800/80 px-5 py-4">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-sky-500 text-sm font-bold text-white shadow-md shadow-indigo-500/25">
            AI
          </div>
          <div>
            <div className="text-sm font-semibold text-white">Telegram AI</div>
            <div className="text-xs text-slate-400">Admin Dashboard</div>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          aria-label="Close menu"
          className="rounded-xl p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white lg:hidden"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {visibleItems.map((item) => {
          const Icon = item.icon;
          const active = item.id === page;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                onNavigate(item.id);
                setMobileOpen(false);
              }}
              className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
                active
                  ? "bg-indigo-500/15 text-indigo-300 ring-1 ring-inset ring-indigo-500/25"
                  : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-100"
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="border-t border-slate-800/80 p-4 pb-safe">
        <div className="mb-3 flex items-center justify-between gap-2">
          <div className="min-w-0">
            <div className="truncate text-sm font-medium text-white">{admin?.name}</div>
            <div className="truncate text-xs text-slate-400">{admin?.email}</div>
          </div>
          {admin && <StatusBadge value={admin.role} />}
        </div>
        <button
          type="button"
          onClick={logout}
          className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-700/80 bg-slate-800/80 px-3 py-2.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800 hover:text-white"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign out
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen text-slate-100">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 border-r border-slate-800/80 bg-slate-900/75 backdrop-blur-md lg:block">
        {sidebarContent}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-72 max-w-[82vw] border-r border-slate-800 bg-slate-900 shadow-2xl">
            {sidebarContent}
          </div>
          <div
            className="flex-1 bg-black/65 backdrop-blur-xs"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center justify-between gap-3 border-b border-slate-800/80 bg-slate-950/85 px-4 py-3 backdrop-blur-md lg:hidden">
          <div className="flex min-w-0 items-center gap-2.5">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open menu"
              className="rounded-xl border border-slate-800 bg-slate-900/90 p-2 text-slate-200 transition active:scale-95"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <div className="truncate text-sm font-semibold text-white">
                {currentItem?.label ?? "Telegram AI"}
              </div>
              <div className="truncate text-[11px] text-slate-400">Telegram AI Admin</div>
            </div>
          </div>
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-sky-500 text-xs font-bold text-white shadow-md shadow-indigo-500/20">
            AI
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 pt-4 pb-24 sm:px-6 sm:pt-6 lg:px-8 lg:py-8">
          {children}
        </main>

        <nav
          aria-label="Quick navigation"
          className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t border-slate-800/90 bg-slate-950/92 px-1 pt-1.5 backdrop-blur-md pb-safe lg:hidden"
        >
          {mobileTabs.map((item) => {
            const Icon = item.icon;
            const active = item.id === page;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onNavigate(item.id)}
                className={`flex flex-col items-center justify-center gap-1 rounded-xl py-1.5 text-[11px] font-medium transition ${
                  active ? "text-indigo-400" : "text-slate-400 active:text-slate-200"
                }`}
              >
                <Icon className="h-5 w-5" />
                <span className="truncate">{item.shortLabel ?? item.label}</span>
              </button>
            );
          })}
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            className={`flex flex-col items-center justify-center gap-1 rounded-xl py-1.5 text-[11px] font-medium transition ${
              !MOBILE_TAB_IDS.includes(page) ? "text-indigo-400" : "text-slate-400 active:text-slate-200"
            }`}
          >
            <Menu className="h-5 w-5" />
            <span>More</span>
          </button>
        </nav>
      </div>
    </div>
  );
}
