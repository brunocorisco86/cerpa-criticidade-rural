import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../../api/client";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import type { AuditLogItem, CriticalityWeight, SystemSetting, UserItem } from "../../types";
import { ApiKeysTab } from "./ApiKeysTab";
import { AssetsTab } from "./AssetsTab";
import { GovernanceTab } from "./GovernanceTab";
import { ImportCsvTab } from "./ImportCsvTab";
import { MdmTab } from "./MdmTab";

export function AdminPage() {
  const [tab, setTab] = useState<
    "mdm" | "governance" | "assets" | "settings" | "weights" | "users" | "import" | "keys" | "audit"
  >("mdm");
  const [settings, setSettings] = useState<SystemSetting[]>([]);
  const [settingDrafts, setSettingDrafts] = useState<Record<string, string>>({});
  const [weights, setWeights] = useState<CriticalityWeight[]>([]);
  const [weightDrafts, setWeightDrafts] = useState<Record<number, string>>({});
  const [users, setUsers] = useState<UserItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmAction, setConfirmAction] = useState<{
    title: string;
    description: string;
    confirmLabel: string;
    tone: "primary" | "warning" | "danger";
    run: () => Promise<void>;
  } | null>(null);

  const loadTab = useCallback(async () => {
    setError(null);
    try {
      if (tab === "settings") {
        const rows = await apiRequest<SystemSetting[]>("/admin/settings");
        setSettings(rows);
        const drafts: Record<string, string> = {};
        for (const s of rows) {
          drafts[s.key] =
            typeof s.value_json === "string" ? s.value_json : JSON.stringify(s.value_json);
        }
        setSettingDrafts(drafts);
      } else if (tab === "weights") {
        const rows = await apiRequest<CriticalityWeight[]>("/admin/weights");
        setWeights(rows);
        const drafts: Record<number, string> = {};
        for (const w of rows) {
          drafts[w.id] = String(w.base_weight);
        }
        setWeightDrafts(drafts);
      } else if (tab === "users") {
        setUsers(await apiRequest<UserItem[]>("/admin/users"));
      } else if (tab === "audit") {
        setAuditLogs(await apiRequest<AuditLogItem[]>("/admin/audit"));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao carregar dados administrativos.");
    }
  }, [tab]);

  useEffect(() => {
    void loadTab();
  }, [loadTab]);

  const saveWeight = async (w: CriticalityWeight, rawValue: string) => {
    const base_weight = Number(rawValue);
    if (Number.isNaN(base_weight)) {
      setError("Informe um número válido entre 0 e 100.");
      return;
    }
    try {
      await apiRequest(`/admin/weights/${w.id}`, {
        method: "PUT",
        body: JSON.stringify({ base_weight, age_rules_json: w.age_rules_json })
      });
      setFeedback(`Peso ${w.activity_type} / ${w.structure_type} atualizado para ${base_weight}.`);
      await loadTab();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao salvar peso.");
    }
  };

  const saveSetting = async (item: SystemSetting, rawValue: string) => {
    let parsed: unknown = rawValue;
    if (item.value_type === "int" || item.value_type === "float") {
      const n = Number(rawValue);
      if (Number.isNaN(n)) {
        setError(`O parâmetro "${item.key}" exige valor numérico.`);
        return;
      }
      parsed = n;
    } else if (item.value_type === "bool") {
      if (rawValue === "true" || rawValue === "false") {
        parsed = rawValue === "true";
      } else {
        setError(`O parâmetro "${item.key}" exige true ou false.`);
        return;
      }
    } else {
      try {
        parsed = JSON.parse(rawValue);
      } catch {
        parsed = rawValue;
      }
    }

    try {
      await apiRequest(`/admin/settings/${item.key}`, {
        method: "PUT",
        body: JSON.stringify({ value_json: parsed, description: item.description })
      });
      setFeedback(`Parâmetro "${item.key}" atualizado.`);
      await loadTab();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao salvar parâmetro.");
    }
  };

  const toggleUserActive = async (u: UserItem) => {
    try {
      await apiRequest(`/admin/users/${u.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: !u.is_active })
      });
      setFeedback(
        u.is_active
          ? `Usuário ${u.full_name} desativado e sessões encerradas.`
          : `Usuário ${u.full_name} reativado.`
      );
      await loadTab();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao atualizar usuário.");
    }
  };

  const revokeUserSessions = async (u: UserItem) => {
    try {
      const res = await apiRequest<{ revoked_sessions?: number }>(
        `/admin/users/${u.id}/revoke-sessions`,
        { method: "POST" }
      );
      setFeedback(
        `Sessões de ${u.full_name} revogadas (${res.revoked_sessions ?? 0} ativas encerradas).`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao revogar sessões.");
    }
  };

  return (
    <div className="space-y-4 pb-12">
      <ConfirmDialog
        open={confirmAction !== null}
        title={confirmAction?.title ?? ""}
        description={confirmAction?.description ?? ""}
        confirmLabel={confirmAction?.confirmLabel ?? "Confirmar"}
        tone={confirmAction?.tone ?? "primary"}
        onCancel={() => setConfirmAction(null)}
        onConfirm={async () => {
          const act = confirmAction;
          setConfirmAction(null);
          if (act) await act.run();
        }}
      />

      <div className="flex flex-wrap gap-2">
        {(
          [
            ["mdm", "Cadastro & MDM"],
            ["governance", "Governança"],
            ["assets", "POIs Elétricos"],
            ["settings", "Parâmetros (Fechado)"],
            ["weights", "Pesos"],
            ["users", "Usuários & RBAC"],
            ["import", "Importar CSV"],
            ["keys", "API Keys ERP"],
            ["audit", "Auditoria"]
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => {
              setFeedback(null);
              setError(null);
              setTab(key);
            }}
            className={`rounded-xl px-4 py-2 text-sm font-semibold ${
              tab === key
                ? "bg-teal-700 text-white"
                : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {feedback && (
        <div
          role="status"
          aria-live="polite"
          className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-800"
        >
          {feedback}
        </div>
      )}
      {error && (
        <div
          role="alert"
          aria-live="polite"
          className="rounded-xl border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      {tab === "settings" && (
        <div className="space-y-3">
          {settings.map((s) => {
            const draft = settingDrafts[s.key] ?? "";
            const boundsText =
              s.min_value !== null &&
              s.min_value !== undefined &&
              s.max_value !== null &&
              s.max_value !== undefined
                ? `Faixa permitida: ${s.min_value} a ${s.max_value} ${s.unit || ""}`
                : s.unit
                  ? `Tipo: ${s.unit}`
                  : null;
            return (
              <div key={s.key} className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-sm font-bold text-slate-900">{s.key}</p>
                    <p className="text-xs text-slate-500">{s.description}</p>
                    {boundsText && (
                      <p className="mt-0.5 text-[11px] font-medium text-teal-700">{boundsText}</p>
                    )}
                  </div>
                </div>
                <div className="mt-2 flex flex-wrap gap-2">
                  <input
                    type="text"
                    value={draft}
                    onChange={(e) =>
                      setSettingDrafts((prev) => ({ ...prev, [s.key]: e.target.value }))
                    }
                    className="min-w-[200px] flex-1 rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                  <button
                    type="button"
                    onClick={() =>
                      setConfirmAction({
                        title: `Salvar parâmetro "${s.key}"?`,
                        description: `Novo valor: ${draft}${boundsText ? ` (${boundsText})` : ""}`,
                        confirmLabel: "Salvar parâmetro",
                        tone: "primary",
                        run: () => saveSetting(s, draft)
                      })
                    }
                    className="rounded-xl bg-teal-700 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-800"
                  >
                    Salvar
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {tab === "weights" && (
        <div className="space-y-2">
          {weights.map((w) => {
            const draft = weightDrafts[w.id] ?? String(w.base_weight);
            return (
              <div
                key={w.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200"
              >
                <div>
                  <p className="text-sm font-bold text-slate-900">{w.activity_type}</p>
                  <p className="text-xs text-slate-500">
                    {w.structure_type} • Faixa: 0 a 100 pts (atual: {w.base_weight})
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    min={0}
                    max={100}
                    step={0.5}
                    value={draft}
                    onChange={(e) =>
                      setWeightDrafts((prev) => ({ ...prev, [w.id]: e.target.value }))
                    }
                    className="w-24 rounded-xl border border-slate-300 px-3 py-2 text-right text-sm font-semibold"
                  />
                  <button
                    type="button"
                    onClick={() =>
                      setConfirmAction({
                        title: "Confirmar alteração de peso-base?",
                        description: `${w.activity_type} / ${w.structure_type}: ${w.base_weight} → ${draft} pts.`,
                        confirmLabel: "Salvar peso",
                        tone: "warning",
                        run: () => saveWeight(w, draft)
                      })
                    }
                    className="rounded-xl bg-teal-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-teal-800"
                  >
                    Salvar
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {tab === "users" && (
        <div className="space-y-2">
          {users.map((u) => (
            <div
              key={u.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200"
            >
              <div>
                <p className="text-sm font-bold text-slate-900">{u.full_name}</p>
                <p className="text-xs text-slate-600">
                  CPF: {u.cpf} • Perfil: <strong>{u.role}</strong> •{" "}
                  <span className={u.is_active ? "text-emerald-700" : "text-red-700"}>
                    {u.is_active ? "Ativo" : "Inativo"}
                  </span>
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() =>
                    setConfirmAction({
                      title: "Revogar sessões do usuário?",
                      description: `Todas as sessões ativas de ${u.full_name} serão encerradas imediatamente.`,
                      confirmLabel: "Revogar sessões",
                      tone: "warning",
                      run: () => revokeUserSessions(u)
                    })
                  }
                  className="rounded-xl border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800 hover:bg-amber-100"
                >
                  Revogar sessões
                </button>
                <button
                  type="button"
                  onClick={() =>
                    setConfirmAction({
                      title: u.is_active ? "Desativar usuário?" : "Reativar usuário?",
                      description: u.is_active
                        ? `${u.full_name} perderá o acesso e suas sessões serão revogadas.`
                        : `${u.full_name} voltará a poder autenticar no sistema.`,
                      confirmLabel: u.is_active ? "Desativar" : "Reativar",
                      tone: u.is_active ? "danger" : "primary",
                      run: () => toggleUserActive(u)
                    })
                  }
                  className={`rounded-xl px-3 py-1.5 text-xs font-semibold ${
                    u.is_active
                      ? "bg-red-50 text-red-700 ring-1 ring-red-200 hover:bg-red-100"
                      : "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200 hover:bg-emerald-100"
                  }`}
                >
                  {u.is_active ? "Desativar" : "Reativar"}
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === "mdm" && <MdmTab />}
      {tab === "governance" && <GovernanceTab />}
      {tab === "assets" && <AssetsTab />}
      {tab === "import" && <ImportCsvTab />}
      {tab === "keys" && <ApiKeysTab />}

      {tab === "audit" && (
        <div className="space-y-2">
          {auditLogs.map((log) => (
            <div key={log.id} className="rounded-2xl bg-white p-3 text-xs shadow-sm ring-1 ring-slate-200">
              <span className="font-bold text-slate-900">{log.action}</span>
              <span className="ml-2 text-slate-500">
                {log.resource_type}#{log.resource_id ?? "-"} •{" "}
                {new Date(log.created_at).toLocaleString("pt-BR")}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
