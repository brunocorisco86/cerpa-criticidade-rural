import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../../api/client";
import type { AuditLogItem, CriticalityWeight, SystemSetting, UserItem } from "../../types";
import { ApiKeysTab } from "./ApiKeysTab";
import { AssetsTab } from "./AssetsTab";
import { ImportCsvTab } from "./ImportCsvTab";
import { MdmTab } from "./MdmTab";

export function AdminPage() {
  const [tab, setTab] = useState<
    "mdm" | "assets" | "settings" | "weights" | "users" | "import" | "keys" | "audit"
  >("mdm");
  const [settings, setSettings] = useState<SystemSetting[]>([]);
  const [weights, setWeights] = useState<CriticalityWeight[]>([]);
  const [users, setUsers] = useState<UserItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadTab = useCallback(async () => {
    setError(null);
    try {
      if (tab === "settings") {
        setSettings(await apiRequest<SystemSetting[]>("/admin/settings"));
      } else if (tab === "weights") {
        setWeights(await apiRequest<CriticalityWeight[]>("/admin/weights"));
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
    if (Number.isNaN(base_weight)) return;
    try {
      await apiRequest(`/admin/weights/${w.id}`, {
        method: "PUT",
        body: JSON.stringify({ base_weight, age_rules_json: w.age_rules_json })
      });
      setFeedback(`Peso ${w.activity_type} / ${w.structure_type} atualizado.`);
      await loadTab();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao salvar peso.");
    }
  };

  const saveSetting = async (item: SystemSetting, rawValue: string) => {
    let parsed: unknown = rawValue;
    try {
      parsed = JSON.parse(rawValue);
    } catch {
      parsed = rawValue;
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

  return (
    <div className="space-y-4 pb-12">
      <div className="flex flex-wrap gap-2">
        {(
          [
            ["mdm", "Cadastro & MDM"],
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
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-800">
          {feedback}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
          {error}
        </div>
      )}

      {tab === "settings" && (
        <div className="space-y-3">
          {settings.map((s) => (
            <div key={s.key} className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
              <p className="text-sm font-bold text-slate-900">{s.key}</p>
              <p className="text-xs text-slate-500">{s.description}</p>
              <input
                type="text"
                defaultValue={
                  typeof s.value_json === "string" ? s.value_json : JSON.stringify(s.value_json)
                }
                onBlur={(e) => void saveSetting(s, e.target.value)}
                className="mt-2 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          ))}
        </div>
      )}

      {tab === "weights" && (
        <div className="space-y-2">
          {weights.map((w) => (
            <div
              key={w.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200"
            >
              <div>
                <p className="text-sm font-bold text-slate-900">{w.activity_type}</p>
                <p className="text-xs text-slate-500">{w.structure_type}</p>
              </div>
              <input
                type="number"
                min={0}
                max={100}
                step={0.5}
                defaultValue={w.base_weight}
                onBlur={(e) => void saveWeight(w, e.target.value)}
                className="w-24 rounded-xl border border-slate-300 px-3 py-2 text-right text-sm font-semibold"
              />
            </div>
          ))}
        </div>
      )}

      {tab === "users" && (
        <div className="space-y-2">
          {users.map((u) => (
            <div key={u.id} className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
              <p className="text-sm font-bold text-slate-900">{u.full_name}</p>
              <p className="text-xs text-slate-600">
                CPF: {u.cpf} • Perfil: <strong>{u.role}</strong> •{" "}
                {u.is_active ? "Ativo" : "Inativo"}
              </p>
            </div>
          ))}
        </div>
      )}

      {tab === "mdm" && <MdmTab />}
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
