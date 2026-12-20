import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../../api/client";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { ScoreBadge } from "../../components/ScoreBadge";
import { ScoreBreakdownCard } from "../../components/ScoreBreakdownCard";
import type {
  ActivityType,
  DashboardRankingItem,
  DashboardSummary,
  GeneratorType,
  OutageStatus
} from "../../types";
import { ClustersTab } from "./ClustersTab";
import { HistoryTab } from "./HistoryTab";
import type { MapFocusTarget } from "./PropertyMap";

const STATUS_BADGE: Record<string, string> = {
  OPEN: "SEM ENERGIA",
  ASSUMED: "ASSUMIDO",
  DISPATCHED: "EM DESPACHO",
  REOPENED: "REABERTO"
};

const PAGE_SIZE = 25;

export function CerpaDashboardPage() {
  const [tab, setTab] = useState<"ranking" | "clusters" | "history">("ranking");
  const [mapFocus, setMapFocus] = useState<MapFocusTarget | null>(null);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [activityFilter, setActivityFilter] = useState<"" | ActivityType>("");
  const [generatorFilter, setGeneratorFilter] = useState<"" | GeneratorType>("");
  const [outagesOnly, setOutagesOnly] = useState(false);
  const [regionFilter, setRegionFilter] = useState("");
  const [debouncedRegion, setDebouncedRegion] = useState("");
  const [page, setPage] = useState(0);
  const [autoRefresh, setAutoRefresh] = useState(false);
  const [lastUpdatedAt, setLastUpdatedAt] = useState<number | null>(null);
  const [secondsAgo, setSecondsAgo] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [revealedContacts, setRevealedContacts] = useState<Record<number, string>>({});
  const [detailItem, setDetailItem] = useState<DashboardRankingItem | null>(null);
  const [pendingTransition, setPendingTransition] = useState<{
    outageId: number;
    ucCode: string;
    propertyName: string;
    nextStatus: OutageStatus;
    title: string;
    confirmLabel: string;
    requireReason: boolean;
    tone: "primary" | "warning" | "danger";
  } | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedRegion(regionFilter.trim());
    }, 350);
    return () => window.clearTimeout(timer);
  }, [regionFilter]);

  useEffect(() => {
    setPage(0);
  }, [activityFilter, generatorFilter, debouncedRegion, outagesOnly]);

  const loadRanking = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams();
    if (activityFilter) params.set("activity_type", activityFilter);
    if (generatorFilter) params.set("has_generator", generatorFilter);
    if (debouncedRegion) params.set("region_feeder", debouncedRegion);
    if (outagesOnly) params.set("outages_only", "true");
    params.set("limit", String(PAGE_SIZE));
    params.set("offset", String(page * PAGE_SIZE));

    try {
      const data = await apiRequest<DashboardSummary>(`/dashboard/ranking?${params.toString()}`);
      setSummary(data);
      setLastUpdatedAt(Date.now());
      setSecondsAgo(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao carregar ranking.");
    } finally {
      setLoading(false);
    }
  }, [activityFilter, generatorFilter, debouncedRegion, outagesOnly, page]);

  useEffect(() => {
    void loadRanking();
  }, [loadRanking]);

  useEffect(() => {
    if (!lastUpdatedAt) return;
    const id = window.setInterval(() => {
      setSecondsAgo(Math.max(0, Math.floor((Date.now() - lastUpdatedAt) / 1000)));
    }, 1000);
    return () => window.clearInterval(id);
  }, [lastUpdatedAt]);

  useEffect(() => {
    if (!autoRefresh || tab !== "ranking") return;
    const id = window.setInterval(() => {
      void loadRanking();
    }, 30000);
    return () => window.clearInterval(id);
  }, [autoRefresh, tab, loadRanking]);

  const updateOutage = async (outageId: number, status: OutageStatus, reason?: string) => {
    try {
      await apiRequest(`/outages/${outageId}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status, reason: reason || undefined })
      });
      await loadRanking();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao atualizar atendimento.");
    }
  };

  const revealContact = async (outageId: number) => {
    try {
      const data = await apiRequest<{ producer_phone: string }>(`/outages/${outageId}/contact`);
      setRevealedContacts((prev) => ({
        ...prev,
        [outageId]: data.producer_phone || "Não informado"
      }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao consultar contato.");
    }
  };

  return (
    <div className="space-y-5 pb-12">
      <ConfirmDialog
        open={pendingTransition !== null}
        title={pendingTransition?.title ?? ""}
        description={
          pendingTransition
            ? `UC ${pendingTransition.ucCode} — ${pendingTransition.propertyName}`
            : ""
        }
        confirmLabel={pendingTransition?.confirmLabel ?? "Confirmar"}
        requireReason={pendingTransition?.requireReason ?? false}
        tone={pendingTransition?.tone ?? "primary"}
        reasonLabel="Motivo operacional"
        reasonPlaceholder="Ex.: religador fechado, energia restabelecida na linha..."
        onCancel={() => setPendingTransition(null)}
        onConfirm={async (reason) => {
          const item = pendingTransition;
          setPendingTransition(null);
          if (item) await updateOutage(item.outageId, item.nextStatus, reason);
        }}
      />

      {detailItem && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="detail-dialog-title"
          onClick={() => setDetailItem(null)}
        >
          <div
            className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-2xl bg-white p-5 shadow-2xl ring-1 ring-slate-200"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 border-b border-slate-200 pb-3">
              <div>
                <h2 id="detail-dialog-title" className="text-base font-bold text-slate-900">
                  {detailItem.property_name}
                </h2>
                <p className="text-xs text-slate-600">
                  UC {detailItem.uc_code} • {detailItem.region_feeder || "Sem alimentador"} • Gerador:{" "}
                  <strong>{detailItem.has_generator}</strong>
                </p>
              </div>
              <button
                type="button"
                onClick={() => setDetailItem(null)}
                className="rounded-xl border border-slate-300 px-3 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                Fechar
              </button>
            </div>

            <div className="mt-4 space-y-4">
              <ScoreBreakdownCard
                breakdown={detailItem.active_outage_breakdown}
                policyVersion={detailItem.active_outage_policy_version}
              />

              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
                <p className="font-bold text-slate-900">Contato & Atendimento</p>
                <p className="mt-1">
                  Produtor: <strong>{detailItem.producer_name}</strong> • Telefone:{" "}
                  <strong>
                    {detailItem.active_outage_id && revealedContacts[detailItem.active_outage_id]
                      ? revealedContacts[detailItem.active_outage_id]
                      : detailItem.producer_phone || "s/ telefone"}
                  </strong>
                  {detailItem.active_outage_id && !revealedContacts[detailItem.active_outage_id] && (
                    <button
                      type="button"
                      onClick={() => void revealContact(detailItem.active_outage_id!)}
                      className="ml-2 font-semibold text-teal-700 underline hover:text-teal-900"
                    >
                      Ver contato (auditado)
                    </button>
                  )}
                </p>
                {detailItem.has_active_outage && (
                  <div className="mt-2 grid grid-cols-1 gap-1 sm:grid-cols-3">
                    <span>
                      Aberto:{" "}
                      <strong>
                        {detailItem.active_outage_reported_at
                          ? new Date(detailItem.active_outage_reported_at).toLocaleString("pt-BR")
                          : "-"}
                      </strong>
                    </span>
                    <span>
                      Assumido:{" "}
                      <strong>
                        {detailItem.active_outage_assumed_at
                          ? new Date(detailItem.active_outage_assumed_at).toLocaleString("pt-BR")
                          : "-"}
                      </strong>
                    </span>
                    <span>
                      Despachado:{" "}
                      <strong>
                        {detailItem.active_outage_dispatched_at
                          ? new Date(detailItem.active_outage_dispatched_at).toLocaleString("pt-BR")
                          : "-"}
                      </strong>
                    </span>
                  </div>
                )}
              </div>

              <div>
                <p className="text-xs font-bold text-slate-900">
                  Estruturas vinculadas ({detailItem.structures.length})
                </p>
                <div className="mt-1.5 space-y-1.5">
                  {detailItem.structures.map((st) => (
                    <div
                      key={st.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 px-3 py-2 text-xs"
                    >
                      <span>
                        <strong>{st.label || st.structure_type}</strong> • {st.activity_type} •{" "}
                        {st.status === "ATIVO" ? "Ativo" : "Vazio sanitário"}
                        {st.age_days !== null ? ` • ${st.age_days} d` : ""}
                      </span>
                      <span className="font-bold text-teal-800">
                        {st.criticality_score.toFixed(1)} pts
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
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

        <label className="flex cursor-pointer items-center gap-1.5 px-2 text-xs font-medium text-slate-600">
          <input
            type="checkbox"
            checked={autoRefresh}
            onChange={(e) => setAutoRefresh(e.target.checked)}
            className="h-3.5 w-3.5 rounded border-slate-300 text-teal-700"
          />
          Auto (30s)
        </label>

        <div className="ml-auto flex items-center gap-3">
          {lastUpdatedAt && (
            <span className="text-xs text-slate-500" aria-live="polite">
              Atualizado há {secondsAgo} s
            </span>
          )}
          <button
            type="button"
            onClick={() => void loadRanking()}
            className="rounded-xl bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800"
          >
            Atualizar
          </button>
        </div>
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
                        {STATUS_BADGE[item.active_outage_status || "OPEN"] || "SEM ENERGIA"}
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-600">
                    UC {item.uc_code} • {item.region_feeder || "Sem alimentador"} •{" "}
                    {item.producer_name} (
                    {item.active_outage_id && revealedContacts[item.active_outage_id]
                      ? revealedContacts[item.active_outage_id]
                      : item.producer_phone || "s/ telefone"}
                    )
                    {item.active_outage_id && !revealedContacts[item.active_outage_id] && (
                      <button
                        type="button"
                        onClick={() => void revealContact(item.active_outage_id!)}
                        className="ml-2 font-semibold text-teal-700 underline hover:text-teal-900"
                      >
                        Ver contato
                      </button>
                    )}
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

                <div className="flex flex-wrap items-center gap-2">
                  <ScoreBadge score={item.criticality_score} hasOutage={item.has_active_outage} />
                  <button
                    type="button"
                    onClick={() => setDetailItem(item)}
                    className="rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    Ver detalhes
                  </button>
                  {item.active_outage_id &&
                    (item.active_outage_status === "OPEN" ||
                      item.active_outage_status === "REOPENED") && (
                      <button
                        type="button"
                        onClick={() =>
                          setPendingTransition({
                            outageId: item.active_outage_id!,
                            ucCode: item.uc_code,
                            propertyName: item.property_name,
                            nextStatus: "ASSUMED",
                            title: "Assumir atendimento do chamado",
                            confirmLabel: "Assumir",
                            requireReason: false,
                            tone: "primary"
                          })
                        }
                        className="rounded-xl bg-sky-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-800"
                      >
                        Assumir
                      </button>
                    )}
                  {item.active_outage_id &&
                    (item.active_outage_status === "OPEN" ||
                      item.active_outage_status === "ASSUMED" ||
                      item.active_outage_status === "REOPENED") && (
                      <button
                        type="button"
                        onClick={() =>
                          setPendingTransition({
                            outageId: item.active_outage_id!,
                            ucCode: item.uc_code,
                            propertyName: item.property_name,
                            nextStatus: "DISPATCHED",
                            title: "Confirmar despacho de equipe",
                            confirmLabel: "Despachar equipe",
                            requireReason: false,
                            tone: "warning"
                          })
                        }
                        className="rounded-xl bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-700"
                      >
                        Despachar
                      </button>
                    )}
                  {item.active_outage_id && (
                    <button
                      type="button"
                      onClick={() =>
                        setPendingTransition({
                          outageId: item.active_outage_id!,
                          ucCode: item.uc_code,
                          propertyName: item.property_name,
                          nextStatus: "RESOLVED",
                          title: "Confirmar resolução do chamado",
                          confirmLabel: "Resolver chamado",
                          requireReason: true,
                          tone: "primary"
                        })
                      }
                      className="rounded-xl bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800"
                    >
                      Resolver
                    </button>
                  )}
                </div>
              </div>
            </div>
          ))}

          {summary && summary.total_units > PAGE_SIZE && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-white px-4 py-3 text-xs text-slate-600 shadow-sm ring-1 ring-slate-200">
              <span>
                Mostrando {page * PAGE_SIZE + 1}–
                {Math.min((page + 1) * PAGE_SIZE, summary.total_units)} de {summary.total_units} UCs
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page === 0}
                  onClick={() => setPage((p) => Math.max(0, p - 1))}
                  className="rounded-lg border border-slate-300 px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40"
                >
                  Anterior
                </button>
                <span className="font-semibold text-slate-800">
                  Página {page + 1} de {Math.max(1, Math.ceil(summary.total_units / PAGE_SIZE))}
                </span>
                <button
                  type="button"
                  disabled={(page + 1) * PAGE_SIZE >= summary.total_units}
                  onClick={() => setPage((p) => p + 1)}
                  className="rounded-lg border border-slate-300 px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40"
                >
                  Próxima
                </button>
              </div>
            </div>
          )}
        </div>
      )}
        </>
      )}
    </div>
  );
}
