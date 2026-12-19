import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest } from "../../api/client";
import { ScoreBadge } from "../../components/ScoreBadge";
import type { GeoClustersResponse, GeoPoint } from "../../types";
import type { MapFocusTarget } from "./PropertyMap";

const PropertyMap = lazy(() => import("./PropertyMap"));

type LevelFilter = "ALL" | "OUTAGES" | "CRITICAL" | "MEDIUM";

interface ClustersTabProps {
  initialFocus?: MapFocusTarget | null;
}

export function ClustersTab({ initialFocus = null }: ClustersTabProps) {
  const [data, setData] = useState<GeoClustersResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [levelFilter, setLevelFilter] = useState<LevelFilter>("ALL");
  const [search, setSearch] = useState("");
  const [fullscreen, setFullscreen] = useState(false);
  const [focusTarget, setFocusTarget] = useState<MapFocusTarget | null>(initialFocus);

  useEffect(() => {
    if (initialFocus) {
      setFocusTarget(initialFocus);
    }
  }, [initialFocus]);

  const loadGeo = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await apiRequest<GeoClustersResponse>("/geo/clusters"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao carregar clusters geográficos.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadGeo();
  }, [loadGeo]);

  const filteredPoints = useMemo(() => {
    if (!data) return [];
    const term = search.trim().toLowerCase();
    return data.points.filter((pt) => {
      if (levelFilter === "OUTAGES" && !pt.has_active_outage) return false;
      if (levelFilter === "CRITICAL" && pt.criticality_score < 70) return false;
      if (levelFilter === "MEDIUM" && pt.criticality_score < 40) return false;
      if (
        term &&
        !(
          pt.uc_code.toLowerCase().includes(term) ||
          pt.property_name.toLowerCase().includes(term) ||
          (pt.region_feeder || "").toLowerCase().includes(term)
        )
      ) {
        return false;
      }
      return true;
    });
  }, [data, levelFilter, search]);

  const focusPoint = (pt: GeoPoint) => {
    setFocusTarget({
      lat: pt.latitude,
      lng: pt.longitude,
      zoom: 15,
      ucCode: pt.uc_code,
      key: Date.now()
    });
  };

  if (loading) {
    return <p className="text-sm text-slate-500">Analisando agrupamento de quedas...</p>;
  }
  if (error) {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
        {error}
      </div>
    );
  }
  if (!data) return null;

  const filterBar = (
    <div className="flex flex-wrap items-center gap-2 rounded-2xl bg-white p-3 text-xs shadow-sm ring-1 ring-slate-200">
      {(
        [
          ["ALL", "Todas"],
          ["OUTAGES", "⚡ Quedas ativas"],
          ["CRITICAL", "Críticas (≥70)"],
          ["MEDIUM", "Média+ (≥40)"]
        ] as const
      ).map(([key, label]) => (
        <button
          key={key}
          type="button"
          onClick={() => setLevelFilter(key)}
          className={`rounded-lg px-2.5 py-1.5 font-semibold ${
            levelFilter === key
              ? "bg-teal-700 text-white"
              : "bg-slate-100 text-slate-700 hover:bg-slate-200"
          }`}
        >
          {label}
        </button>
      ))}
      <input
        type="text"
        placeholder="Buscar UC, propriedade ou município..."
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        className="min-w-[180px] flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
      />
      <button
        type="button"
        onClick={() => void loadGeo()}
        className="rounded-lg bg-slate-800 px-3 py-1.5 font-semibold text-white hover:bg-slate-900"
      >
        Atualizar
      </button>
    </div>
  );

  const mapElement = (
    <Suspense
      fallback={
        <div className="flex h-[430px] items-center justify-center rounded-2xl bg-white text-sm text-slate-500 ring-1 ring-slate-200">
          Carregando mapa interativo...
        </div>
      }
    >
      <PropertyMap
        points={filteredPoints}
        clusters={data.clusters}
        assets={data.assets}
        focusTarget={focusTarget}
        fullscreen={fullscreen}
        onToggleFullscreen={() => setFullscreen((prev) => !prev)}
      />
    </Suspense>
  );

  return (
    <div className="space-y-4">
      {fullscreen ? (
        <div className="fixed inset-0 z-50 flex flex-col gap-2 bg-slate-100 p-3">
          {filterBar}
          <div className="flex-1">{mapElement}</div>
        </div>
      ) : (
        <>
          {filterBar}
          {mapElement}
        </>
      )}

      <section className="space-y-2">
        <h3 className="text-sm font-bold text-slate-900">
          Clusters Detectados ({data.clusters.length})
        </h3>
        {data.clusters.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-4 text-center text-xs text-slate-500">
            Nenhum agrupamento suspeito de abertura de religador/alimentador no momento.
          </div>
        ) : (
          data.clusters.map((cluster) => (
            <button
              key={cluster.cluster_id}
              type="button"
              onClick={() => {
                if (cluster.center_lat !== null && cluster.center_lng !== null) {
                  setFocusTarget({
                    lat: cluster.center_lat,
                    lng: cluster.center_lng,
                    zoom: 12,
                    key: Date.now()
                  });
                }
              }}
              className="w-full rounded-2xl border border-red-300 bg-red-50 p-4 text-left shadow-sm transition hover:bg-red-100"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <p className="text-sm font-bold text-red-900">⚠️ {cluster.reason}</p>
                  <p className="mt-0.5 text-xs text-red-800">
                    {cluster.outage_count} UCs afetadas
                    {cluster.region_feeder ? ` • Região ${cluster.region_feeder}` : ""}
                    {cluster.total_animals_at_risk > 0
                      ? ` • ${cluster.total_animals_at_risk.toLocaleString("pt-BR")} animais em risco`
                      : ""}
                  </p>
                  <p className="mt-1 text-[11px] font-semibold text-red-700">
                    Clique para centralizar no mapa • UCs: {cluster.uc_codes.join(", ")}
                  </p>
                  {cluster.nearest_asset_code && (
                    <p className="mt-1 inline-block rounded-lg bg-indigo-100 px-2 py-0.5 text-[11px] font-semibold text-indigo-900">
                      🔌 POI mais próximo: {cluster.nearest_asset_code} ({cluster.nearest_asset_type}) —{" "}
                      {cluster.nearest_asset_distance_km?.toFixed(2)} km
                    </p>
                  )}
                </div>
                <ScoreBadge score={cluster.max_criticality} hasOutage />
              </div>
            </button>
          ))
        )}
      </section>

      <section className="space-y-2">
        <h3 className="text-sm font-bold text-slate-900">
          Propriedades Filtradas ({filteredPoints.length}) — clique para focar no mapa
        </h3>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {filteredPoints.slice(0, 60).map((pt) => (
            <button
              key={pt.consumer_unit_id}
              type="button"
              onClick={() => focusPoint(pt)}
              className={`flex items-center justify-between gap-2 rounded-2xl bg-white p-3 text-left text-xs shadow-sm ring-1 transition hover:bg-slate-50 ${
                pt.has_active_outage ? "ring-red-400" : "ring-slate-200"
              }`}
            >
              <div>
                <p className="font-bold text-slate-900">
                  {pt.property_name} ({pt.uc_code})
                </p>
                <p className="text-slate-500">
                  {pt.region_feeder || "Sem município/alimentador"} • {pt.latitude.toFixed(3)},{" "}
                  {pt.longitude.toFixed(3)}
                </p>
              </div>
              <ScoreBadge score={pt.criticality_score} hasOutage={pt.has_active_outage} />
            </button>
          ))}
        </div>
      </section>
    </div>
  );
}
