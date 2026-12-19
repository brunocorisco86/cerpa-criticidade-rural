import { useCallback, useEffect, useState, type FormEvent } from "react";
import { apiRequest } from "../../api/client";

interface MdmSummary {
  total_producers: number;
  total_units: number;
  total_structures: number;
  units_missing_gps: number;
  units_missing_feeder: number;
  structures_missing_housing_date: number;
  structures_empty_sanitary: number;
  producers_missing_external_id: number;
  completeness_percent: number;
}

interface MdmProducer {
  id: number;
  cpf: string;
  full_name: string;
  phone: string;
  is_active: boolean;
  external_id: string | null;
  unit_count: number;
  structure_count: number;
}

interface MdmUnit {
  id: number;
  uc_code: string;
  property_name: string;
  region_feeder: string | null;
  has_generator: string;
  owner_name: string;
  structure_count: number;
  missing_gps: boolean;
  missing_feeder: boolean;
}

export function MdmTab() {
  const [summary, setSummary] = useState<MdmSummary | null>(null);
  const [producers, setProducers] = useState<MdmProducer[]>([]);
  const [units, setUnits] = useState<MdmUnit[]>([]);
  const [view, setView] = useState<"producers" | "units">("producers");
  const [query, setQuery] = useState("");
  const [missingGpsOnly, setMissingGpsOnly] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Create producer form
  const [newCpf, setNewCpf] = useState("");
  const [newName, setNewName] = useState("");
  const [newPhone, setNewPhone] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newExternalId, setNewExternalId] = useState("");

  const loadData = useCallback(async () => {
    setError(null);
    try {
      const [sumData, prodData, unitData] = await Promise.all([
        apiRequest<MdmSummary>("/admin/mdm/summary"),
        apiRequest<MdmProducer[]>(
          `/admin/mdm/producers?limit=60${query.trim() ? `&q=${encodeURIComponent(query.trim())}` : ""}`
        ),
        apiRequest<MdmUnit[]>(
          `/admin/mdm/units?limit=60${missingGpsOnly ? "&missing_gps_only=true" : ""}${
            query.trim() ? `&q=${encodeURIComponent(query.trim())}` : ""
          }`
        )
      ]);
      setSummary(sumData);
      setProducers(prodData);
      setUnits(unitData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao carregar dados MDM.");
    }
  }, [query, missingGpsOnly]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleCreateProducer = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      await apiRequest("/admin/users", {
        method: "POST",
        body: JSON.stringify({
          cpf: newCpf,
          full_name: newName,
          phone: newPhone,
          password: newPassword,
          role: "PRODUTOR",
          external_id: newExternalId || null
        })
      });
      setNewCpf("");
      setNewName("");
      setNewPhone("");
      setNewPassword("");
      setNewExternalId("");
      setMessage("Produtor cadastrado com sucesso.");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao cadastrar produtor.");
    }
  };

  return (
    <div className="space-y-4">
      {summary && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-teal-200">
            <p className="text-xs font-medium text-teal-700">Completude MDM</p>
            <p className="mt-1 text-2xl font-bold text-teal-800">{summary.completeness_percent}%</p>
          </div>
          <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
            <p className="text-xs font-medium text-slate-500">Produtores / UCs</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">
              {summary.total_producers} / {summary.total_units}
            </p>
          </div>
          <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-amber-200">
            <p className="text-xs font-medium text-amber-700">UCs sem GPS</p>
            <p className="mt-1 text-2xl font-bold text-amber-700">{summary.units_missing_gps}</p>
          </div>
          <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
            <p className="text-xs font-medium text-slate-500">Vazio sanitário</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">
              {summary.structures_empty_sanitary}
            </p>
          </div>
        </div>
      )}

      <form
        onSubmit={handleCreateProducer}
        className="space-y-3 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200"
      >
        <h3 className="text-sm font-bold text-slate-900">Cadastrar Novo Produtor</h3>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
          <input
            type="text"
            required
            placeholder="CPF"
            value={newCpf}
            onChange={(e) => setNewCpf(e.target.value)}
            className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            type="text"
            required
            placeholder="Nome completo (ou anonimizado)"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            type="text"
            placeholder="Telefone"
            value={newPhone}
            onChange={(e) => setNewPhone(e.target.value)}
            className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            type="password"
            required
            minLength={8}
            placeholder="Senha inicial (mín. 8 chars)"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            type="text"
            placeholder="ID externo / ERP (opcional)"
            value={newExternalId}
            onChange={(e) => setNewExternalId(e.target.value)}
            className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
          />
          <button
            type="submit"
            className="rounded-xl bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800"
          >
            Cadastrar Produtor
          </button>
        </div>
      </form>

      {message && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => setView("producers")}
          className={`rounded-xl px-3 py-2 text-xs font-semibold ${
            view === "producers" ? "bg-slate-900 text-white" : "bg-white text-slate-700 ring-1 ring-slate-200"
          }`}
        >
          Produtores ({producers.length})
        </button>
        <button
          type="button"
          onClick={() => setView("units")}
          className={`rounded-xl px-3 py-2 text-xs font-semibold ${
            view === "units" ? "bg-slate-900 text-white" : "bg-white text-slate-700 ring-1 ring-slate-200"
          }`}
        >
          UCs / Propriedades ({units.length})
        </button>
        <input
          type="text"
          placeholder="Buscar por nome, CPF, UC ou ID externo..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="min-w-[200px] flex-1 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs"
        />
        {view === "units" && (
          <label className="flex items-center gap-1.5 text-xs font-medium text-slate-700">
            <input
              type="checkbox"
              checked={missingGpsOnly}
              onChange={(e) => setMissingGpsOnly(e.target.checked)}
            />
            Somente sem GPS
          </label>
        )}
      </div>

      {view === "producers" ? (
        <div className="space-y-2">
          {producers.map((p) => (
            <div
              key={p.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-white p-3 text-xs shadow-sm ring-1 ring-slate-200"
            >
              <div>
                <p className="text-sm font-bold text-slate-900">{p.full_name}</p>
                <p className="text-slate-600">
                  CPF: {p.cpf} • Ext: <code>{p.external_id || "—"}</code>
                </p>
              </div>
              <span className="rounded-full bg-slate-100 px-2.5 py-1 font-semibold text-slate-700">
                {p.unit_count} UC(s) • {p.structure_count} estr.
              </span>
            </div>
          ))}
        </div>
      ) : (
        <div className="space-y-2">
          {units.map((u) => (
            <div
              key={u.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-white p-3 text-xs shadow-sm ring-1 ring-slate-200"
            >
              <div>
                <p className="text-sm font-bold text-slate-900">
                  {u.property_name} ({u.uc_code})
                </p>
                <p className="text-slate-600">
                  {u.owner_name} • {u.region_feeder || "Sem município/alimentador"} •{" "}
                  {u.structure_count} estrutura(s)
                </p>
              </div>
              <div className="flex gap-1.5">
                {u.missing_gps && (
                  <span className="rounded-full bg-amber-100 px-2 py-0.5 font-semibold text-amber-800">
                    Sem GPS
                  </span>
                )}
                {u.missing_feeder && (
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 font-semibold text-slate-700">
                    Sem região
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
