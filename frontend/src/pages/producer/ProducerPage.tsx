import { useCallback, useEffect, useState, type FormEvent } from "react";
import { apiRequest } from "../../api/client";
import { ScoreBadge } from "../../components/ScoreBadge";
import {
  enqueueOutage,
  flushOutageQueue,
  generateClientEventId,
  getPendingOutageCount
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

const GENERATOR_LABELS: Record<GeneratorType, string> = {
  NONE: "Sem gerador",
  MANUAL: "Manual",
  AUTO: "Automático (QTA)"
};

export function ProducerPage() {
  const [units, setUnits] = useState<ConsumerUnit[]>([]);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pendingOffline, setPendingOffline] = useState<number>(() => getPendingOutageCount());

  // New UC form
  const [ucCode, setUcCode] = useState("");
  const [propertyName, setPropertyName] = useState("");
  const [regionFeeder, setRegionFeeder] = useState("");
  const [hasGenerator, setHasGenerator] = useState<GeneratorType>("NONE");
  const [coords, setCoords] = useState<{ lat: number | null; lng: number | null }>({
    lat: null,
    lng: null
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

  useEffect(() => {
    const syncQueue = async () => {
      const res = await flushOutageQueue();
      setPendingOffline(res.remaining);
      if (res.sent > 0) {
        setMessage(`${res.sent} alerta(s) offline enviado(s) automaticamente!`);
        await loadUnits();
      }
    };
    void syncQueue();
    window.addEventListener("online", syncQueue);
    return () => window.removeEventListener("online", syncQueue);
  }, [loadUnits]);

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
          lng: Number(pos.coords.longitude.toFixed(5))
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
      setCoords({ lat: null, lng: null });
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
      await loadUnits();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao atualizar status.");
    }
  };

  const reportOutage = async (unitId: number) => {
    setError(null);
    setMessage(null);
    const clientEventId = generateClientEventId();
    const note = "Registrado pelo produtor via PWA";
    if (typeof navigator !== "undefined" && !navigator.onLine) {
      enqueueOutage({ consumer_unit_id: unitId, severity_note: note, client_event_id: clientEventId });
      setPendingOffline(getPendingOutageCount());
      setMessage("Sem sinal: alerta salvo na fila offline e será enviado automaticamente.");
      return;
    }
    try {
      await apiRequest("/outages", {
        method: "POST",
        body: JSON.stringify({
          consumer_unit_id: unitId,
          severity_note: note,
          client_event_id: clientEventId
        })
      });
      setMessage("Queda de energia registrada! A equipe CERPA já foi sinalizada.");
      await loadUnits();
    } catch {
      enqueueOutage({ consumer_unit_id: unitId, severity_note: note, client_event_id: clientEventId });
      setPendingOffline(getPendingOutageCount());
      setMessage("Falha de conexão: alerta salvo na fila offline para reenvio automático.");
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
      {pendingOffline > 0 && (
        <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm font-medium text-amber-800">
          {pendingOffline} alerta(s) aguardando sinal — envio automático ao reconectar.
        </div>
      )}
      {message && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-800">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700">
          {error}
        </div>
      )}

      <section className="space-y-3">
        <h2 className="text-lg font-bold text-slate-900">Minhas Unidades Consumidoras</h2>
        {loading ? (
          <p className="text-sm text-slate-500">Carregando...</p>
        ) : units.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-5 text-center text-sm text-slate-600">
            Nenhuma UC cadastrada ainda. Use o formulário abaixo.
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
                  onClick={() => void reportOutage(unit.id)}
                  className="mt-4 w-full rounded-xl bg-red-600 px-4 py-4 text-base font-extrabold text-white shadow-md transition hover:bg-red-700 active:scale-[0.98]"
                >
                  ⚡ Estou sem energia
                </button>
              )}

              {unit.has_active_outage && unit.active_outage_id !== null && (
                <button
                  type="button"
                  onClick={() => void confirmPowerRestored(unit.active_outage_id!)}
                  className="mt-2 w-full rounded-xl border border-emerald-600 bg-emerald-50 px-4 py-3 text-sm font-bold text-emerald-800 hover:bg-emerald-100"
                >
                  ✅ Energia voltou
                </button>
              )}

              {unit.structures.length > 0 && (
                <div className="mt-4 space-y-2 border-t border-slate-100 pt-3">
                  {unit.structures.map((s) => (
                    <div
                      key={s.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-slate-50 px-3 py-2 text-xs"
                    >
                      <div>
                        <span className="font-semibold text-slate-800">
                          {s.label || s.activity_type}
                        </span>
                        <span className="ml-1.5 text-slate-500">
                          {s.structure_type}
                          {s.age_days !== null ? ` • ${s.age_days}d` : ""}
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <ScoreBadge score={s.criticality_score} />
                        <button
                          type="button"
                          onClick={() => void toggleStructureStatus(s.id, s.status)}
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
          ))
        )}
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
              ? `GPS salvo: ${coords.lat}, ${coords.lng}`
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
                    {opt}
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
  );
}
