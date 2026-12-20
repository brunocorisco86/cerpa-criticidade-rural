import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../../api/client";
import type {
  CatalogEquivalence,
  OutboxEntry,
  ScoringSimulationResponse
} from "../../types";

export function GovernanceTab() {
  const [outbox, setOutbox] = useState<OutboxEntry[]>([]);
  const [equivalence, setEquivalence] = useState<CatalogEquivalence | null>(null);
  const [simResult, setSimResult] = useState<ScoringSimulationResponse | null>(null);
  const [simBonus, setSimBonus] = useState("22");
  const [simGenNone, setSimGenNone] = useState("1.0");
  const [simGenManual, setSimGenManual] = useState("0.65");
  const [simGenAuto, setSimGenAuto] = useState("0.30");
  const [simVersion, setSimVersion] = useState("v1.1-preview");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setError(null);
    try {
      const [outboxData, eqData] = await Promise.all([
        apiRequest<OutboxEntry[]>("/admin/outbox?limit=30"),
        apiRequest<CatalogEquivalence>("/admin/catalog/equivalence")
      ]);
      setOutbox(outboxData);
      setEquivalence(eqData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao carregar painel de governança.");
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleProcessOutbox = async () => {
    setBusy(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await apiRequest<{ processed?: number; sent?: number; failed?: number }>(
        "/admin/outbox/process",
        { method: "POST" }
      );
      setFeedback(
        `Fila processada: ${res.processed ?? 0} analisados, ${res.sent ?? 0} enviados, ${res.failed ?? 0} falhas.`
      );
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao processar fila de notificações.");
    } finally {
      setBusy(false);
    }
  };

  const handleSimulate = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await apiRequest<ScoringSimulationResponse>("/admin/scoring/simulate", {
        method: "POST",
        body: JSON.stringify({
          candidate_outage_bonus: Number(simBonus),
          candidate_gen_none: Number(simGenNone),
          candidate_gen_manual: Number(simGenManual),
          candidate_gen_auto: Number(simGenAuto),
          candidate_policy_version: simVersion.trim() || "preview"
        })
      });
      setSimResult(res);
      setFeedback(
        `Simulação concluída sobre ${res.total_units_evaluated} UCs (variação média: ${res.avg_delta >= 0 ? "+" : ""}${res.avg_delta} pts). Nenhuma alteração foi salva.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao executar simulação de política.");
    } finally {
      setBusy(false);
    }
  };

  const pendingCount = outbox.filter((o) => o.status === "PENDING").length;
  const failedCount = outbox.filter((o) => o.status === "FAILED").length;

  return (
    <div className="space-y-5">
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

      {/* Equivalência de Catálogo Agnóstico */}
      <section className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-slate-900">Equivalência de Catálogo Agnóstico</h3>
            <p className="text-xs text-slate-500">
              Verifica se todos os pesos legados coincidem com o catálogo multi-atividade.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadData()}
            className="rounded-xl border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            Revalidar
          </button>
        </div>

        {equivalence ? (
          <div className="mt-3 flex flex-wrap items-center gap-3 text-xs">
            <span
              className={`rounded-full px-2.5 py-1 font-bold ${
                equivalence.equivalent
                  ? "bg-emerald-100 text-emerald-800"
                  : "bg-red-100 text-red-800"
              }`}
            >
              {equivalence.equivalent ? "Equivalente (100%)" : "Divergência detectada"}
            </span>
            <span className="text-slate-600">
              Estruturas verificadas: <strong>{equivalence.total_checked}</strong>
            </span>
            <span className="text-slate-600">
              Divergências: <strong>{equivalence.mismatches_count}</strong>
            </span>
          </div>
        ) : (
          <p className="mt-2 text-xs text-slate-500">Carregando equivalência...</p>
        )}
      </section>

      {/* Simulador de Política de Score */}
      <section className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
        <h3 className="text-sm font-bold text-slate-900">Simulador de Política de Criticidade</h3>
        <p className="text-xs text-slate-500">
          Simula o impacto de novos parâmetros sobre a base atual antes de alterar a política ativa.
        </p>

        <form onSubmit={handleSimulate} className="mt-3 grid gap-2 sm:grid-cols-5">
          <label className="text-xs text-slate-600">
            Versão candidata
            <input
              type="text"
              value={simVersion}
              onChange={(e) => setSimVersion(e.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-300 px-2.5 py-1.5 text-sm text-slate-900"
            />
          </label>
          <label className="text-xs text-slate-600">
            Bônus queda (0–50)
            <input
              type="number"
              step="0.5"
              min={0}
              max={50}
              value={simBonus}
              onChange={(e) => setSimBonus(e.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-300 px-2.5 py-1.5 text-sm text-slate-900"
            />
          </label>
          <label className="text-xs text-slate-600">
            Sem gerador (0–2)
            <input
              type="number"
              step="0.05"
              min={0}
              max={2}
              value={simGenNone}
              onChange={(e) => setSimGenNone(e.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-300 px-2.5 py-1.5 text-sm text-slate-900"
            />
          </label>
          <label className="text-xs text-slate-600">
            Ger. manual (0–2)
            <input
              type="number"
              step="0.05"
              min={0}
              max={2}
              value={simGenManual}
              onChange={(e) => setSimGenManual(e.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-300 px-2.5 py-1.5 text-sm text-slate-900"
            />
          </label>
          <label className="text-xs text-slate-600">
            Ger. automático (0–2)
            <input
              type="number"
              step="0.05"
              min={0}
              max={2}
              value={simGenAuto}
              onChange={(e) => setSimGenAuto(e.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-300 px-2.5 py-1.5 text-sm text-slate-900"
            />
          </label>
          <div className="sm:col-span-5">
            <button
              type="submit"
              disabled={busy}
              className="rounded-xl bg-teal-700 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
            >
              {busy ? "Simulando..." : "Simular impacto (somente leitura)"}
            </button>
          </div>
        </form>

        {simResult && (
          <div className="mt-4 overflow-x-auto">
            <p className="mb-2 text-xs text-slate-600">
              Política atual: <strong>{simResult.current_policy_version}</strong> → Candidata:{" "}
              <strong>{simResult.candidate_policy_version}</strong> • UCs avaliadas:{" "}
              <strong>{simResult.total_units_evaluated}</strong> • Delta médio:{" "}
              <strong>
                {simResult.avg_delta >= 0 ? "+" : ""}
                {simResult.avg_delta} pts
              </strong>
            </p>
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-1.5 pr-3">UC</th>
                  <th className="py-1.5 pr-3">Atividade / Tipo</th>
                  <th className="py-1.5 pr-3">Gerador</th>
                  <th className="py-1.5 pr-3 text-right">Atual</th>
                  <th className="py-1.5 pr-3 text-right">Simulado</th>
                  <th className="py-1.5 text-right">Delta</th>
                </tr>
              </thead>
              <tbody>
                {simResult.scenarios.slice(0, 15).map((sc) => (
                  <tr key={sc.uc_code} className="border-b border-slate-100">
                    <td className="py-1.5 pr-3 font-semibold text-slate-900">{sc.uc_code}</td>
                    <td className="py-1.5 pr-3 text-slate-600">
                      {sc.activity_type} / {sc.structure_type}
                    </td>
                    <td className="py-1.5 pr-3 text-slate-600">{sc.has_generator}</td>
                    <td className="py-1.5 pr-3 text-right">{sc.current_score.toFixed(1)}</td>
                    <td className="py-1.5 pr-3 text-right font-semibold">
                      {sc.simulated_score.toFixed(1)}
                    </td>
                    <td
                      className={`py-1.5 text-right font-bold ${
                        sc.delta > 0
                          ? "text-red-700"
                          : sc.delta < 0
                            ? "text-emerald-700"
                            : "text-slate-500"
                      }`}
                    >
                      {sc.delta >= 0 ? "+" : ""}
                      {sc.delta.toFixed(1)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Outbox de Notificações */}
      <section className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-slate-900">Outbox de Notificações</h3>
            <p className="text-xs text-slate-500">
              Pendentes: <strong>{pendingCount}</strong> • Falhas definitivas:{" "}
              <strong>{failedCount}</strong> • Últimos {outbox.length} registros
            </p>
          </div>
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleProcessOutbox()}
            className="rounded-xl bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-700 disabled:opacity-60"
          >
            Processar fila agora
          </button>
        </div>

        {outbox.length === 0 ? (
          <p className="mt-3 text-xs text-slate-500">Nenhum evento na fila de notificações.</p>
        ) : (
          <div className="mt-3 space-y-2">
            {outbox.slice(0, 10).map((entry) => (
              <div
                key={entry.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-100 bg-slate-50 px-3 py-2 text-xs"
              >
                <div>
                  <span className="font-bold text-slate-900">#{entry.id}</span>{" "}
                  <span className="text-slate-600">
                    Chamado #{entry.outage_report_id ?? "-"} • Tentativas: {entry.attempts}/
                    {entry.max_attempts}
                  </span>
                  {entry.last_error && (
                    <p className="mt-0.5 text-[11px] text-red-700">Erro: {entry.last_error}</p>
                  )}
                </div>
                <span
                  className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${
                    entry.status === "SENT"
                      ? "bg-emerald-100 text-emerald-800"
                      : entry.status === "FAILED"
                        ? "bg-red-100 text-red-800"
                        : "bg-amber-100 text-amber-800"
                  }`}
                >
                  {entry.status}
                </span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
