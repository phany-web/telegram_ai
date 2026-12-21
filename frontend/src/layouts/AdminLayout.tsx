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
  icon: typeof LayoutDashboard;
  superAdminOnly?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "users", label: "Users", icon: Users },
  { id: "providers", label: "AI Providers", icon: Bot },
  { id: "models", label: "AI Models", icon: Cpu },
  { id: "conversations", label: "Conversations", icon: MessageSquare },
  { id: "images", label: "Images", icon: Image },
  { id: "documents", label: "Documents", icon: FileText },
  { id: "analytics", label: "Analytics", icon: BarChart3 },
  { id: "announcements", label: "Announcements", icon: Megaphone },
  { id: "audit", label: "Audit Logs", icon: ScrollText },
  { id: "admins", label: "Administrators", icon: Shield, superAdminOnly: true },
  { id: "settings", label: "Settings", icon: Settings },
];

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

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-500 text-sm font-bold text-white">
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
          className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 lg:hidden"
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
              className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
                active
                  ? "bg-indigo-500/15 text-indigo-300"
                  : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-100"
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="border-t border-slate-800 p-4">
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
          className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800 hover:text-white"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign out
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      <aside className="hidden w-64 shrink-0 border-r border-slate-800 bg-slate-900/60 lg:block">
        {sidebarContent}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div className="w-64 bg-slate-900 shadow-xl">{sidebarContent}</div>
          <div className="flex-1 bg-black/60" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-slate-800 bg-slate-900/40 px-4 py-3 lg:hidden">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Open menu"
            className="rounded-lg p-1.5 text-slate-300 hover:bg-slate-800"
          >
            <Menu className="h-5 w-5" />
          </button>
          <span className="text-sm font-semibold text-white">Telegram AI Admin</span>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
