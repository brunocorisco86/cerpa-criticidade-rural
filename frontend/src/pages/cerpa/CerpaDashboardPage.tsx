import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../../api/client";
import { ScoreBadge } from "../../components/ScoreBadge";
import type { ActivityType, DashboardSummary, GeneratorType, OutageStatus } from "../../types";
import { ClustersTab } from "./ClustersTab";
import { HistoryTab } from "./HistoryTab";
import type { MapFocusTarget } from "./PropertyMap";

export function CerpaDashboardPage() {
  const [tab, setTab] = useState<"ranking" | "clusters" | "history">("ranking");
  const [mapFocus, setMapFocus] = useState<MapFocusTarget | null>(null);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [activityFilter, setActivityFilter] = useState<"" | ActivityType>("");
  const [generatorFilter, setGeneratorFilter] = useState<"" | GeneratorType>("");
  const [outagesOnly, setOutagesOnly] = useState(false);
  const [regionFilter, setRegionFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadRanking = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams();
    if (activityFilter) params.set("activity_type", activityFilter);
    if (generatorFilter) params.set("has_generator", generatorFilter);
    if (regionFilter.trim()) params.set("region_feeder", regionFilter.trim());
    if (outagesOnly) params.set("outages_only", "true");

    try {
      const data = await apiRequest<DashboardSummary>(`/dashboard/ranking?${params.toString()}`);
      setSummary(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao carregar ranking.");
    } finally {
      setLoading(false);
    }
  }, [activityFilter, generatorFilter, regionFilter, outagesOnly]);

  useEffect(() => {
    void loadRanking();
  }, [loadRanking]);

  const updateOutage = async (outageId: number, status: OutageStatus) => {
    try {
      await apiRequest(`/outages/${outageId}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status })
      });
      await loadRanking();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao atualizar atendimento.");
    }
  };

  return (
    <div className="space-y-5 pb-12">
      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => setTab("ranking")}
          className={`rounded-xl px-4 py-2 text-sm font-semibold ${
            tab === "ranking"
              ? "bg-teal-700 text-white"
              : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50"
          }`}
        >
          Fila Atual
        </button>
        <button
          type="button"
          onClick={() => setTab("clusters")}
          className={`rounded-xl px-4 py-2 text-sm font-semibold ${
            tab === "clusters"
              ? "bg-teal-700 text-white"
              : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50"
          }`}
        >
          Clusters & Mapa
        </button>
        <button
          type="button"
          onClick={() => setTab("history")}
          className={`rounded-xl px-4 py-2 text-sm font-semibold ${
            tab === "history"
              ? "bg-teal-700 text-white"
              : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50"
          }`}
        >
          Histórico & MTTR
        </button>
      </div>

      {tab === "clusters" ? (
        <ClustersTab initialFocus={mapFocus} />
      ) : tab === "history" ? (
        <HistoryTab />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
          <p className="text-xs font-medium text-slate-500">UCs monitoradas</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">{summary?.total_units ?? "-"}</p>
        </div>
        <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-red-200">
          <p className="text-xs font-medium text-red-600">Quedas ativas</p>
          <p className="mt-1 text-2xl font-bold text-red-700">{summary?.active_outages ?? "-"}</p>
        </div>
        <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-amber-200">
          <p className="text-xs font-medium text-amber-700">Em despacho</p>
          <p className="mt-1 text-2xl font-bold text-amber-700">{summary?.dispatched_outages ?? "-"}</p>
        </div>
        <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
          <p className="text-xs font-medium text-slate-500">UCs críticas</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">{summary?.critical_units ?? "-"}</p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 rounded-2xl bg-white p-3 shadow-sm ring-1 ring-slate-200">
        <select
          value={activityFilter}
          onChange={(e) => setActivityFilter(e.target.value as "" | ActivityType)}
          className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">Todas atividades</option>
          <option value="AVICULTURA">Avicultura</option>
          <option value="SUINOCULTURA">Suinocultura</option>
          <option value="PISCICULTURA">Piscicultura</option>
        </select>

        <select
          value={generatorFilter}
          onChange={(e) => setGeneratorFilter(e.target.value as "" | GeneratorType)}
          className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">Qualquer gerador</option>
          <option value="NONE">Sem gerador</option>
          <option value="MANUAL">Manual</option>
          <option value="AUTO">Automático</option>
        </select>

        <input
          type="text"
          placeholder="Filtrar alimentador..."
          value={regionFilter}
          onChange={(e) => setRegionFilter(e.target.value)}
          className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
        />

        <label className="flex cursor-pointer items-center gap-2 px-2 text-sm font-medium text-slate-700">
          <input
            type="checkbox"
            checked={outagesOnly}
            onChange={(e) => setOutagesOnly(e.target.checked)}
            className="h-4 w-4 rounded border-slate-300 text-red-600"
          />
          Somente quedas ativas
        </label>

        <button
          type="button"
          onClick={() => void loadRanking()}
          className="ml-auto rounded-xl bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800"
        >
          Atualizar
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-slate-500">Carregando ranking...</p>
      ) : (
        <div className="space-y-3">
          {summary?.items.map((item) => (
            <div
              key={item.consumer_unit_id}
              className={`rounded-2xl bg-white p-4 shadow-sm ring-1 ${
                item.has_active_outage ? "ring-red-400" : "ring-slate-200"
              }`}
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-base font-bold text-slate-900">{item.property_name}</span>
                    {item.has_active_outage && (
                      <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs font-bold text-red-700">
                        {item.active_outage_status === "DISPATCHED" ? "EM DESPACHO" : "SEM ENERGIA"}
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-600">
                    UC {item.uc_code} • {item.region_feeder || "Sem alimentador"} •{" "}
                    {item.producer_name} ({item.producer_phone || "s/ telefone"})
                  </p>
                  {item.latitude !== null && item.longitude !== null && (
                    <button
                      type="button"
                      onClick={() => {
                        setMapFocus({
                          lat: item.latitude!,
                          lng: item.longitude!,
                          zoom: 15,
                          ucCode: item.uc_code,
                          key: Date.now()
                        });
                        setTab("clusters");
                      }}
                      className="mt-1 inline-block text-xs font-semibold text-teal-700 underline"
                    >
                      📍 Focar no mapa ({item.latitude.toFixed(3)}, {item.longitude.toFixed(3)})
                    </button>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  <ScoreBadge score={item.criticality_score} hasOutage={item.has_active_outage} />
                  {item.active_outage_id && item.active_outage_status === "OPEN" && (
                    <button
                      type="button"
                      onClick={() => void updateOutage(item.active_outage_id!, "DISPATCHED")}
                      className="rounded-xl bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-700"
                    >
                      Despachar
                    </button>
                  )}
                  {item.active_outage_id && (
                    <button
                      type="button"
                      onClick={() => void updateOutage(item.active_outage_id!, "RESOLVED")}
                      className="rounded-xl bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800"
                    >
                      Resolver
                    </button>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
        </>
      )}
    </div>
  );
}
