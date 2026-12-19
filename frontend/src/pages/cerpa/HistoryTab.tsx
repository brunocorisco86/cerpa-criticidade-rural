import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../../api/client";
import type { HistorySummary } from "../../types";

export function HistoryTab() {
  const [days, setDays] = useState<30 | 90>(30);
  const [history, setHistory] = useState<HistorySummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setHistory(await apiRequest<HistorySummary>(`/dashboard/history?days=${days}`));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao carregar histórico.");
    } finally {
      setLoading(false);
    }
  }, [days]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        {([30, 90] as const).map((period) => (
          <button
            key={period}
            type="button"
            onClick={() => setDays(period)}
            className={`rounded-xl px-4 py-2 text-sm font-semibold ${
              days === period
                ? "bg-teal-700 text-white"
                : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50"
            }`}
          >
            Últimos {period} dias
          </button>
        ))}
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading || !history ? (
        <p className="text-sm text-slate-500">Carregando indicadores históricos...</p>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
              <p className="text-xs font-medium text-slate-500">Quedas no período</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">{history.total_outages}</p>
            </div>
            <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-emerald-200">
              <p className="text-xs font-medium text-emerald-700">Resolvidas</p>
              <p className="mt-1 text-2xl font-bold text-emerald-700">{history.resolved_outages}</p>
            </div>
            <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
              <p className="text-xs font-medium text-slate-500">MTTR médio</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">
                {history.mttr_avg_minutes !== null ? `${history.mttr_avg_minutes} min` : "-"}
              </p>
            </div>
            <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-amber-200">
              <p className="text-xs font-medium text-amber-700">MTTR p90</p>
              <p className="mt-1 text-2xl font-bold text-amber-700">
                {history.mttr_p90_minutes !== null ? `${history.mttr_p90_minutes} min` : "-"}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
              <h3 className="mb-3 text-sm font-bold text-slate-900">Alimentadores mais afetados</h3>
              {history.top_feeders.length === 0 ? (
                <p className="text-xs text-slate-500">Sem quedas registradas no período.</p>
              ) : (
                <ul className="space-y-2 text-sm">
                  {history.top_feeders.map((f) => (
                    <li key={f.region_feeder} className="flex items-center justify-between">
                      <span className="font-medium text-slate-800">{f.region_feeder}</span>
                      <span className="text-xs text-slate-600">
                        {f.outage_count} quedas
                        {f.avg_duration_minutes !== null ? ` • ${f.avg_duration_minutes} min` : ""}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
              <h3 className="mb-3 text-sm font-bold text-slate-900">UCs com maior recorrência</h3>
              {history.top_units.length === 0 ? (
                <p className="text-xs text-slate-500">Sem recorrências no período.</p>
              ) : (
                <ul className="space-y-2 text-sm">
                  {history.top_units.map((u) => (
                    <li key={u.consumer_unit_id} className="flex items-center justify-between">
                      <span className="font-medium text-slate-800">
                        {u.property_name} ({u.uc_code})
                      </span>
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-bold text-slate-700">
                        {u.outage_count}x
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
