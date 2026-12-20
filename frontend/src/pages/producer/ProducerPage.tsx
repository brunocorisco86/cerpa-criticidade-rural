import { useCallback, useEffect, useState, type FormEvent } from "react";
import { apiRequest } from "../../api/client";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { ScoreBadge } from "../../components/ScoreBadge";
import {
  enqueueOutage,
  flushOutageQueue,
  generateClientEventId,
  readOutageQueue,
  removeQueuedOutage,
  type QueuedOutage
} from "../../offline/outageQueue";
import type {
  ActivityType,
  ConsumerUnit,
  GeneratorType,
  StructureStatus,
  StructureType
} from "../../types";

const STRUCTURE_OPTIONS: Record<ActivityType, StructureType[]> = {
  AVICULTURA: ["ISOPAINEL", "FECHADO", "CORTINA"],
  SUINOCULTURA: ["FECHADO", "ISOPAINEL", "CORTINA"],
  PISCICULTURA: ["REVESTIDO", "ESCAVADO"]
};

const ACTIVITY_LABELS: Record<ActivityType, string> = {
  AVICULTURA: "Avicultura",
  SUINOCULTURA: "Suinocultura",
  PISCICULTURA: "Piscicultura"
};

const STRUCTURE_LABELS: Record<StructureType, string> = {
  ISOPAINEL: "Isotérmico / Dark House",
  FECHADO: "Climatizado / Fechado",
  CORTINA: "Convencional / Cortina",
  REVESTIDO: "Tanque Revestido / Intensivo",
  ESCAVADO: "Açude Escavado"
};

const GENERATOR_LABELS: Record<GeneratorType, string> = {
  NONE: "Sem gerador",
  MANUAL: "Manual",
  AUTO: "Automático (QTA)"
};

export function ProducerPage() {
  const [subTab, setSubTab] = useState<"emergency" | "units" | "structures">("emergency");
  const [units, setUnits] = useState<ConsumerUnit[]>([]);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [queuedItems, setQueuedItems] = useState<QueuedOutage[]>(() => readOutageQueue());
  const [syncingQueue, setSyncingQueue] = useState(false);
  const [pendingAction, setPendingAction] = useState<{
    title: string;
    description: string;
    confirmLabel: string;
    tone: "danger" | "primary" | "warning";
    run: () => Promise<void>;
  } | null>(null);

  // New UC form
  const [ucCode, setUcCode] = useState("");
  const [propertyName, setPropertyName] = useState("");
  const [regionFeeder, setRegionFeeder] = useState("");
  const [hasGenerator, setHasGenerator] = useState<GeneratorType>("NONE");
  const [coords, setCoords] = useState<{
    lat: number | null;
    lng: number | null;
    accuracy: number | null;
    capturedAt: string | null;
  }>({
    lat: null,
    lng: null,
    accuracy: null,
    capturedAt: null
  });

  // New structure form
  const [targetUnitId, setTargetUnitId] = useState<number | null>(null);
  const [label, setLabel] = useState("");
  const [activityType, setActivityType] = useState<ActivityType>("AVICULTURA");
  const [structureType, setStructureType] = useState<StructureType>("ISOPAINEL");
  const [housingDate, setHousingDate] = useState("");
  const [animalCount, setAnimalCount] = useState("");

  const loadUnits = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiRequest<ConsumerUnit[]>("/units");
      setUnits(data);
      if (data.length > 0 && targetUnitId === null) {
        setTargetUnitId(data[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao carregar suas unidades.");
    } finally {
      setLoading(false);
    }
  }, [targetUnitId]);

  useEffect(() => {
    void loadUnits();
  }, [loadUnits]);

  const syncQueue = useCallback(async () => {
    setSyncingQueue(true);
    try {
      const res = await flushOutageQueue();
      setQueuedItems(readOutageQueue());
      if (res.sent > 0) {
        setMessage(`${res.sent} alerta(s) offline enviado(s) com sucesso!`);
        await loadUnits();
      }
    } finally {
      setSyncingQueue(false);
    }
  }, [loadUnits]);

  useEffect(() => {
    void syncQueue();
    window.addEventListener("online", syncQueue);
    return () => window.removeEventListener("online", syncQueue);
  }, [syncQueue]);

  const captureGps = () => {
    if (!navigator.geolocation) {
      setError("Geolocalização não disponível neste dispositivo.");
      return;
    }
    setError(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setCoords({
          lat: Number(pos.coords.latitude.toFixed(5)),
          lng: Number(pos.coords.longitude.toFixed(5)),
          accuracy: Math.round(pos.coords.accuracy),
          capturedAt: new Date().toLocaleTimeString("pt-BR")
        });
        setMessage("GPS capturado com sucesso!");
      },
      () => setError("Não foi possível obter o GPS. Verifique a permissão do navegador."),
      { enableHighAccuracy: true, timeout: 10000 }
    );
  };

  const handleCreateUnit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      await apiRequest<ConsumerUnit>("/units", {
        method: "POST",
        body: JSON.stringify({
          uc_code: ucCode,
          property_name: propertyName,
          region_feeder: regionFeeder || null,
          latitude: coords.lat,
          longitude: coords.lng,
          has_generator: hasGenerator
        })
      });
      setUcCode("");
      setPropertyName("");
      setRegionFeeder("");
      setCoords({ lat: null, lng: null, accuracy: null, capturedAt: null });
      setMessage("Unidade Consumidora cadastrada.");
      await loadUnits();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao salvar UC.");
    }
  };

  const handleCreateStructure = async (e: FormEvent) => {
    e.preventDefault();
    if (!targetUnitId) return;
    setError(null);
    setMessage(null);
    try {
      await apiRequest("/units/structures", {
        method: "POST",
        body: JSON.stringify({
          consumer_unit_id: targetUnitId,
          label: label || null,
          activity_type: activityType,
          structure_type: structureType,
          status: "ATIVO",
          housing_date: housingDate || null,
          animal_count: animalCount ? Number(animalCount) : null
        })
      });
      setLabel("");
      setHousingDate("");
      setAnimalCount("");
      setMessage("Estrutura adicionada.");
      await loadUnits();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao adicionar estrutura.");
    }
  };

  const toggleStructureStatus = async (structureId: number, current: StructureStatus) => {
    const next: StructureStatus = current === "ATIVO" ? "VAZIO_SANITARIO" : "ATIVO";
    try {
      await apiRequest(`/units/structures/${structureId}`, {
        method: "PATCH",
        body: JSON.stringify({ status: next })
      });
      setMessage(
        next === "VAZIO_SANITARIO"
          ? "Estrutura marcada em vazio sanitário (score zerado)."
          : "Estrutura reativada na fila de criticidade."
      );
      await loadUnits();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao atualizar status.");
    }
  };

  const reportOutage = async (unit: ConsumerUnit) => {
    setError(null);
    setMessage(null);
    const clientEventId = generateClientEventId();
    const note = "Registrado pelo produtor via PWA";
    if (typeof navigator !== "undefined" && !navigator.onLine) {
      enqueueOutage({
        consumer_unit_id: unit.id,
        property_name: `${unit.property_name} (${unit.uc_code})`,
        severity_note: note,
        client_event_id: clientEventId
      });
      setQueuedItems(readOutageQueue());
      setMessage("Sem sinal: alerta salvo na fila offline e será enviado automaticamente.");
      return;
    }
    try {
      await apiRequest("/outages", {
        method: "POST",
        body: JSON.stringify({
          consumer_unit_id: unit.id,
          severity_note: note,
          client_event_id: clientEventId
        })
      });
      setMessage("Queda de energia recebida pela CERPA!");
      await loadUnits();
    } catch {
      enqueueOutage({
        consumer_unit_id: unit.id,
        property_name: `${unit.property_name} (${unit.uc_code})`,
        severity_note: note,
        client_event_id: clientEventId
      });
      setQueuedItems(readOutageQueue());
      setMessage("Falha de conexão: alerta salvo na fila offline para reenvio.");
    }
  };

  const confirmPowerRestored = async (outageId: number) => {
    setError(null);
    setMessage(null);
    try {
      await apiRequest(`/outages/${outageId}/producer-restore`, {
        method: "POST",
        body: JSON.stringify({ note: "Energia restabelecida (check-in do produtor)" })
      });
      setMessage("Obrigado! Retorno de energia registrado.");
      await loadUnits();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao registrar retorno de energia.");
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-5 pb-20">
      <ConfirmDialog
        open={pendingAction !== null}
        title={pendingAction?.title ?? ""}
        description={pendingAction?.description ?? ""}
        confirmLabel={pendingAction?.confirmLabel ?? "Confirmar"}
        tone={pendingAction?.tone ?? "primary"}
        onCancel={() => setPendingAction(null)}
        onConfirm={async () => {
          const action = pendingAction;
          setPendingAction(null);
          if (action) await action.run();
        }}
      />

      {/* Sub-navegação mobile-first */}
      <nav aria-label="Seções do produtor" className="grid grid-cols-3 gap-2">
        {(
          [
            ["emergency", "Emergência"],
            ["units", "Minhas UCs"],
            ["structures", "Estruturas"]
          ] as const
        ).map(([key, labelText]) => (
          <button
            key={key}
            type="button"
            onClick={() => setSubTab(key)}
            className={`rounded-xl px-3 py-2.5 text-sm font-bold transition ${
              subTab === key
                ? "bg-teal-700 text-white shadow-sm"
                : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50"
            }`}
          >
            {labelText}
          </button>
        ))}
      </nav>

      {queuedItems.length > 0 && (
        <div
          role="status"
          aria-live="polite"
          className="space-y-2 rounded-2xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-900"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-bold">
              {queuedItems.length} alerta(s) na fila offline aguardando envio
            </span>
            <button
              type="button"
              disabled={syncingQueue}
              onClick={() => void syncQueue()}
              className="rounded-lg bg-amber-700 px-3 py-1.5 font-semibold text-white hover:bg-amber-800 disabled:opacity-50"
            >
              {syncingQueue ? "Enviando..." : "Tentar enviar agora"}
            </button>
          </div>
          {queuedItems.map((item) => (
            <div
              key={item.client_event_id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-white/80 px-3 py-2"
            >
              <div>
                <p className="font-semibold text-slate-900">
                  {item.property_name || `UC #${item.consumer_unit_id}`}
                </p>
                <p className="text-[11px] text-amber-800">
                  Status: {item.state === "FAILED" ? "Falhou — tentar novamente" : "Aguardando sinal"}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setQueuedItems(removeQueuedOutage(item.client_event_id))}
                className="rounded-lg border border-amber-400 px-2.5 py-1 font-semibold text-amber-900 hover:bg-amber-100"
              >
                Descartar
              </button>
            </div>
          ))}
        </div>
      )}

      {message && (
        <div
          role="status"
          aria-live="polite"
          className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-800"
        >
          {message}
        </div>
      )}
      {error && (
        <div
          role="alert"
          aria-live="assertive"
          className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700"
        >
          {error}
        </div>
      )}

      {/* SUB-ABA 1: EMERGÊNCIA */}
      {subTab === "emergency" && (
        <section className="space-y-3">
          <h2 className="text-lg font-bold text-slate-900">Acionar Falta de Energia</h2>
          {loading ? (
            <p className="text-sm text-slate-500">Carregando...</p>
          ) : units.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-5 text-center text-sm text-slate-600">
              Nenhuma UC cadastrada ainda. Acesse a aba <strong>Minhas UCs</strong> para cadastrar.
            </div>
          ) : (
            units.map((unit) => (
              <div key={unit.id} className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-base font-bold text-slate-900">{unit.property_name}</p>
                    <p className="text-xs text-slate-600">
                      UC {unit.uc_code} • {GENERATOR_LABELS[unit.has_generator]}
                    </p>
                  </div>
                  <ScoreBadge score={unit.max_criticality} hasOutage={unit.has_active_outage} />
                </div>

                {unit.has_active_outage ? (
                  <div
                    role="status"
                    className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl border-2 border-dashed border-amber-400 bg-amber-50 px-4 py-3 text-sm font-semibold text-amber-900"
                  >
                    <span className="inline-block h-2.5 w-2.5 animate-pulse rounded-full bg-amber-500" />
                    <span>Chamado aberto — aguardando equipe CERPA</span>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() =>
                      setPendingAction({
                        title: "Confirmar falta de energia",
                        description: `Deseja abrir um chamado de falta de energia para ${unit.property_name} (UC ${unit.uc_code})?`,
                        confirmLabel: "Sim, estou sem energia",
                        tone: "danger",
                        run: () => reportOutage(unit)
                      })
                    }
                    className="mt-4 w-full rounded-xl bg-red-600 px-4 py-4 text-base font-extrabold text-white shadow-md transition hover:bg-red-700 active:scale-[0.98]"
                  >
                    ⚡ Estou sem energia
                  </button>
                )}

                {unit.has_active_outage && unit.active_outage_id !== null && (
                  <button
                    type="button"
                    onClick={() =>
                      setPendingAction({
                        title: "Confirmar retorno de energia",
                        description: `Confirmar que a energia voltou em ${unit.property_name} (UC ${unit.uc_code})? Isso encerrará o chamado aberto.`,
                        confirmLabel: "Sim, energia voltou",
                        tone: "primary",
                        run: () => confirmPowerRestored(unit.active_outage_id!)
                      })
                    }
                    className="mt-2 w-full rounded-xl border border-emerald-600 bg-emerald-50 px-4 py-3 text-sm font-bold text-emerald-800 hover:bg-emerald-100"
                  >
                    ✅ Energia voltou
                  </button>
                )}
              </div>
            ))
          )}
        </section>
      )}

      {/* SUB-ABA 2: MINHAS UCs */}
      {subTab === "units" && (
        <div className="space-y-4">
          <section className="space-y-2">
            <h2 className="text-lg font-bold text-slate-900">Unidades Cadastradas ({units.length})</h2>
            {units.map((unit) => (
              <div key={unit.id} className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-sm font-bold text-slate-900">{unit.property_name}</p>
                    <p className="text-xs text-slate-600">
                      UC {unit.uc_code} • {unit.region_feeder || "Sem alimentador"} •{" "}
                      {GENERATOR_LABELS[unit.has_generator]}
                    </p>
                    <p className="mt-1 text-[11px] text-slate-500">
                      {unit.latitude !== null && unit.longitude !== null
                        ? `GPS: ${unit.latitude.toFixed(4)}, ${unit.longitude.toFixed(4)}`
                        : "GPS não informado"}
                    </p>
                  </div>
                  <ScoreBadge score={unit.max_criticality} hasOutage={unit.has_active_outage} />
                </div>
              </div>
            ))}
          </section>

          <section className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
            <h3 className="mb-3 text-base font-bold text-slate-900">Cadastrar Nova UC</h3>
            <form onSubmit={handleCreateUnit} className="space-y-3">
              <input
                type="text"
                placeholder="Código da UC (ex.: UC-900123)"
                value={ucCode}
                onChange={(e) => setUcCode(e.target.value)}
                required
                className="w-full rounded-xl border border-slate-300 px-3.5 py-3 text-sm"
              />
              <input
                type="text"
                placeholder="Nome da propriedade"
                value={propertyName}
                onChange={(e) => setPropertyName(e.target.value)}
                required
                className="w-full rounded-xl border border-slate-300 px-3.5 py-3 text-sm"
              />
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <input
                  type="text"
                  placeholder="Região / Alimentador (opcional)"
                  value={regionFeeder}
                  onChange={(e) => setRegionFeeder(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-3 text-sm"
                />
                <select
                  value={hasGenerator}
                  onChange={(e) => setHasGenerator(e.target.value as GeneratorType)}
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-3 text-sm"
                >
                  <option value="NONE">Sem gerador</option>
                  <option value="MANUAL">Gerador manual</option>
                  <option value="AUTO">Gerador automático (QTA)</option>
                </select>
              </div>
              <button
                type="button"
                onClick={captureGps}
                className="w-full rounded-xl border border-teal-600 bg-teal-50 px-4 py-3 text-sm font-semibold text-teal-800 hover:bg-teal-100"
              >
                {coords.lat !== null
                  ? `GPS capturado (${coords.lat}, ${coords.lng} • ±${coords.accuracy ?? "?"}m às ${coords.capturedAt ?? ""})`
                  : "📍 Capturar localização GPS (1 toque)"}
              </button>
              <button
                type="submit"
                className="w-full rounded-xl bg-teal-700 px-4 py-3.5 text-sm font-bold text-white hover:bg-teal-800"
              >
                Salvar UC
              </button>
            </form>
          </section>
        </div>
      )}

      {/* SUB-ABA 3: ESTRUTURAS */}
      {subTab === "structures" && (
        <div className="space-y-4">
          <section className="space-y-3">
            <h2 className="text-lg font-bold text-slate-900">Estruturas Produtivas</h2>
            <p className="text-xs text-slate-600">
              Marcar uma estrutura em <strong>vazio sanitário</strong> zera sua criticidade para
              evitar priorização indevida durante o período sem lote.
            </p>
            {units.map((unit) => (
              <div key={unit.id} className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
                <p className="text-sm font-bold text-slate-900">
                  {unit.property_name} <span className="text-xs text-slate-500">({unit.uc_code})</span>
                </p>
                {unit.structures.length === 0 ? (
                  <p className="mt-2 text-xs text-slate-500">Nenhuma estrutura cadastrada nesta UC.</p>
                ) : (
                  <div className="mt-3 space-y-2">
                    {unit.structures.map((s) => (
                      <div
                        key={s.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-slate-50 px-3 py-2 text-xs"
                      >
                        <div>
                          <span className="font-semibold text-slate-800">
                            {s.label || ACTIVITY_LABELS[s.activity_type]}
                          </span>
                          <span className="ml-1.5 text-slate-500">
                            {STRUCTURE_LABELS[s.structure_type] || s.structure_type}
                            {s.age_days !== null ? ` • ${s.age_days}d` : ""}
                          </span>
                        </div>
                        <div className="flex items-center gap-2">
                          <ScoreBadge score={s.criticality_score} />
                          <button
                            type="button"
                            onClick={() =>
                              setPendingAction({
                                title:
                                  s.status === "ATIVO"
                                    ? "Marcar vazio sanitário"
                                    : "Reativar estrutura",
                                description:
                                  s.status === "ATIVO"
                                    ? `Marcar "${s.label || ACTIVITY_LABELS[s.activity_type]}" em vazio sanitário zera a criticidade desta estrutura. Confirmar?`
                                    : `Reativar "${s.label || ACTIVITY_LABELS[s.activity_type]}" na fila de criticidade?`,
                                confirmLabel:
                                  s.status === "ATIVO" ? "Confirmar vazio" : "Confirmar reativação",
                                tone: "warning",
                                run: () => toggleStructureStatus(s.id, s.status)
                              })
                            }
                            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-100"
                          >
                            {s.status === "ATIVO" ? "Marcar vazio" : "Reativar"}
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </section>

          {units.length > 0 && (
            <section className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
              <h3 className="mb-3 text-base font-bold text-slate-900">Adicionar Estrutura</h3>
              <form onSubmit={handleCreateStructure} className="space-y-3">
                <select
                  value={targetUnitId ?? ""}
                  onChange={(e) => setTargetUnitId(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-3 text-sm"
                >
                  {units.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.property_name} ({u.uc_code})
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  placeholder="Identificação (ex.: Aviário 1)"
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-3 text-sm"
                />
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <select
                    value={activityType}
                    onChange={(e) => {
                      const next = e.target.value as ActivityType;
                      setActivityType(next);
                      setStructureType(STRUCTURE_OPTIONS[next][0]);
                    }}
                    className="w-full rounded-xl border border-slate-300 px-3.5 py-3 text-sm"
                  >
                    <option value="AVICULTURA">Avicultura</option>
                    <option value="SUINOCULTURA">Suinocultura</option>
                    <option value="PISCICULTURA">Piscicultura</option>
                  </select>
                  <select
                    value={structureType}
                    onChange={(e) => setStructureType(e.target.value as StructureType)}
                    className="w-full rounded-xl border border-slate-300 px-3.5 py-3 text-sm"
                  >
                    {STRUCTURE_OPTIONS[activityType].map((opt) => (
                      <option key={opt} value={opt}>
                        {STRUCTURE_LABELS[opt]}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <input
                    type="date"
                    value={housingDate}
                    onChange={(e) => setHousingDate(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3.5 py-3 text-sm"
                  />
                  <input
                    type="number"
                    min={0}
                    placeholder="Nº de animais (opcional)"
                    value={animalCount}
                    onChange={(e) => setAnimalCount(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3.5 py-3 text-sm"
                  />
                </div>
                <button
                  type="submit"
                  className="w-full rounded-xl bg-teal-700 px-4 py-3.5 text-sm font-bold text-white hover:bg-teal-800"
                >
                  Salvar Estrutura
                </button>
              </form>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
