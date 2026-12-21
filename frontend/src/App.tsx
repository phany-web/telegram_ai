import { useState } from "react";
import { AuthProvider, useAuth } from "./hooks/useAuth";
import { AdminLayout, type NavPage } from "./layouts/AdminLayout";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { ConversationsPage, DocumentsPage, ImagesPage } from "./pages/ContentPages";
import { LoginPage } from "./pages/LoginPage";
import { ModelsPage } from "./pages/ModelsPage";
import { AdminsPage, AnnouncementsPage, AuditLogsPage, SettingsPage } from "./pages/OpsPages";
import { OverviewPage } from "./pages/OverviewPage";
import { ProvidersPage } from "./pages/ProvidersPage";
import { UsersPage } from "./pages/UsersPage";

function DashboardShell() {
  const { admin, loading } = useAuth();
  const [page, setPage] = useState<NavPage>("overview");

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-950 text-sm text-slate-400">
        Loading…
      </div>
    );
  }
  if (!admin) {
    return <LoginPage />;
  }

  return (
    <AdminLayout page={page} onNavigate={setPage}>
      {page === "overview" && <OverviewPage />}
      {page === "users" && <UsersPage />}
      {page === "providers" && <ProvidersPage />}
      {page === "models" && <ModelsPage />}
      {page === "conversations" && <ConversationsPage />}
      {page === "images" && <ImagesPage />}
      {page === "documents" && <DocumentsPage />}
      {page === "analytics" && <AnalyticsPage />}
      {page === "announcements" && <AnnouncementsPage />}
      {page === "audit" && <AuditLogsPage />}
      {page === "admins" && admin.role === "super_admin" && <AdminsPage />}
      {page === "settings" && <SettingsPage />}
    </AdminLayout>
  );
}

export function App() {
  return (
    <AuthProvider>
      <DashboardShell />
    </AuthProvider>
  );
}
