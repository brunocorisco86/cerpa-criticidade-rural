import { useState } from "react";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import { LoginPage } from "./pages/LoginPage";
import { AdminPage } from "./pages/admin/AdminPage";
import { CerpaDashboardPage } from "./pages/cerpa/CerpaDashboardPage";
import { ProducerPage } from "./pages/producer/ProducerPage";

type View = "producer" | "cerpa" | "admin";

function AppShell() {
  const { session, logout } = useAuth();
  const defaultView: View =
    session?.role === "PRODUTOR" ? "producer" : session?.role === "ADMIN_COOP" ? "cerpa" : "cerpa";
  const [view, setView] = useState<View>(defaultView);

  if (!session) {
    return <LoginPage />;
  }

  const canSeeCerpa = session.role === "OPERADOR_CERPA" || session.role === "ADMIN_COOP";
  const canSeeAdmin = session.role === "ADMIN_COOP";

  const activeView: View =
    view === "admin" && !canSeeAdmin
      ? "producer"
      : view === "cerpa" && !canSeeCerpa
        ? "producer"
        : session.role === "PRODUTOR"
          ? "producer"
          : view;

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="sticky top-0 z-10 border-b border-teal-800 bg-teal-700 text-white shadow-sm">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3">
          <div>
            <h1 className="text-base font-bold leading-tight">CERPA Rural</h1>
            <p className="text-xs text-teal-100">
              {session.full_name} • {session.role}
            </p>
          </div>
          <button
            type="button"
            onClick={logout}
            className="rounded-lg bg-teal-800 px-3 py-1.5 text-xs font-semibold hover:bg-teal-900"
          >
            Sair
          </button>
        </div>

        {(canSeeCerpa || canSeeAdmin) && (
          <nav className="mx-auto flex max-w-5xl gap-1 px-4 pb-2">
            {canSeeCerpa && (
              <button
                type="button"
                onClick={() => setView("cerpa")}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                  activeView === "cerpa" ? "bg-white text-teal-800" : "text-teal-100 hover:bg-teal-600"
                }`}
              >
                Painel CERPA
              </button>
            )}
            <button
              type="button"
              onClick={() => setView("producer")}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                activeView === "producer"
                  ? "bg-white text-teal-800"
                  : "text-teal-100 hover:bg-teal-600"
              }`}
            >
              Visão Produtor
            </button>
            {canSeeAdmin && (
              <button
                type="button"
                onClick={() => setView("admin")}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                  activeView === "admin" ? "bg-white text-teal-800" : "text-teal-100 hover:bg-teal-600"
                }`}
              >
                Administração
              </button>
            )}
          </nav>
        )}
      </header>

      <main className="mx-auto max-w-5xl px-4 pt-5">
        {activeView === "producer" && <ProducerPage />}
        {activeView === "cerpa" && canSeeCerpa && <CerpaDashboardPage />}
        {activeView === "admin" && canSeeAdmin && <AdminPage />}
      </main>
    </div>
  );
}

export function App() {
  return (
    <AuthProvider>
      <AppShell />
    </AuthProvider>
  );
}
