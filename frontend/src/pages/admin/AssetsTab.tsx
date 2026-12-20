import { useCallback, useEffect, useState, type FormEvent } from "react";
import { apiRequest } from "../../api/client";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import type { ElectricalAsset, SystemSetting } from "../../types";

const ASSET_LABELS: Record<ElectricalAsset["asset_type"], string> = {
  FEEDER: "Alimentador",
  RECLOSER: "Religador",
  FUSE_SWITCH: "Chave Fusível",
  TRANSFORMER: "Transformador"
};

const CLUSTER_KEYS = new Set([
  "cluster_min_outages",
  "cluster_radius_km",
  "cluster_window_minutes"
]);

export function AssetsTab() {
  const [assets, setAssets] = useState<ElectricalAsset[]>([]);
  const [clusterSettings, setClusterSettings] = useState<SystemSetting[]>([]);
  const [assetType, setAssetType] = useState<ElectricalAsset["asset_type"]>("RECLOSER");
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [lat, setLat] = useState("");
  const [lng, setLng] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<ElectricalAsset | null>(null);

  const loadData = useCallback(async () => {
    setError(null);
    try {
      const [assetRows, settingRows] = await Promise.all([
        apiRequest<ElectricalAsset[]>("/geo/assets"),
        apiRequest<SystemSetting[]>("/admin/settings")
      ]);
      setAssets(assetRows);
      setClusterSettings(settingRows.filter((s) => CLUSTER_KEYS.has(s.key)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao carregar POIs elétricos.");
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setFeedback(null);
    try {
      await apiRequest("/geo/assets", {
        method: "POST",
        body: JSON.stringify({
          asset_type: assetType,
          code,
          name,
          latitude: lat ? Number(lat.replace(",", ".")) : null,
          longitude: lng ? Number(lng.replace(",", ".")) : null
        })
      });
      setCode("");
      setName("");
      setLat("");
      setLng("");
      setFeedback("POI elétrico cadastrado e pronto para correlação no mapa.");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao cadastrar POI elétrico.");
    }
  };

  const handleDelete = async (id: number) => {
    setError(null);
    setFeedback(null);
    try {
      await apiRequest(`/geo/assets/${id}`, { method: "DELETE" });
      setFeedback("POI elétrico removido.");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao remover POI.");
    }
  };

  const saveClusterSetting = async (item: SystemSetting, rawValue: string) => {
    const numeric = Number(rawValue);
    if (Number.isNaN(numeric)) return;
    try {
      await apiRequest(`/admin/settings/${item.key}`, {
        method: "PUT",
        body: JSON.stringify({ value_json: numeric, description: item.description })
      });
      setFeedback(`Parâmetro "${item.key}" atualizado.`);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao salvar parâmetro.");
    }
  };

  return (
    <div className="space-y-4">
      <ConfirmDialog
        open={pendingDelete !== null}
        title="Remover POI elétrico"
        description={
          pendingDelete
            ? `Remover ${pendingDelete.code} — ${pendingDelete.name} do mapa e da correlação de clusters?`
            : ""
        }
        confirmLabel="Remover POI"
        tone="danger"
        onCancel={() => setPendingDelete(null)}
        onConfirm={async () => {
          const item = pendingDelete;
          setPendingDelete(null);
          if (item) await handleDelete(item.id);
        }}
      />
      <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
        <h3 className="text-sm font-bold text-slate-900">
          Regras de Correlação de Clusters (Haversine)
        </h3>
        <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
          {clusterSettings.map((s) => (
            <label key={s.key} className="block text-xs">
              <span className="font-semibold text-slate-700">{s.key}</span>
              <input
                type="number"
                step="any"
                defaultValue={String(s.value_json)}
                onBlur={(e) => void saveClusterSetting(s, e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-semibold"
              />
              <span className="mt-0.5 block text-[11px] text-slate-500">{s.description}</span>
            </label>
          ))}
        </div>
      </div>

      <form
        onSubmit={handleCreate}
        className="space-y-3 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200"
      >
        <h3 className="text-sm font-bold text-slate-900">
          Cadastrar POI da Rede Elétrica (Alimentador / Religador / Chave / Transformador)
        </h3>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
          <select
            value={assetType}
            onChange={(e) => setAssetType(e.target.value as ElectricalAsset["asset_type"])}
            className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
          >
            <option value="RECLOSER">Religador</option>
            <option value="FEEDER">Alimentador</option>
            <option value="FUSE_SWITCH">Chave Fusível</option>
            <option value="TRANSFORMER">Transformador</option>
          </select>
          <input
            type="text"
            required
            placeholder="Código (ex.: REL-TOL-01)"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            type="text"
            required
            placeholder="Nome / Referência"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            type="text"
            placeholder="Latitude (ex.: -24.741)"
            value={lat}
            onChange={(e) => setLat(e.target.value)}
            className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            type="text"
            placeholder="Longitude (ex.: -53.635)"
            value={lng}
            onChange={(e) => setLng(e.target.value)}
            className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
          />
          <button
            type="submit"
            className="rounded-xl bg-indigo-700 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-800"
          >
            Salvar POI Elétrico
          </button>
        </div>
      </form>

      {feedback && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
          {feedback}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="space-y-2">
        {assets.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-4 text-center text-xs text-slate-500">
            Nenhum POI da rede elétrica cadastrado ainda.
          </div>
        ) : (
          assets.map((a) => (
            <div
              key={a.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-white p-3 text-xs shadow-sm ring-1 ring-slate-200"
            >
              <div>
                <p className="text-sm font-bold text-slate-900">
                  {a.code} — {a.name}
                </p>
                <p className="text-slate-600">
                  {ASSET_LABELS[a.asset_type]} •{" "}
                  {a.latitude !== null && a.longitude !== null
                    ? `${a.latitude.toFixed(3)}, ${a.longitude.toFixed(3)}`
                    : "Sem GPS"}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setPendingDelete(a)}
                className="rounded-lg border border-red-300 px-3 py-1 font-semibold text-red-700 hover:bg-red-50"
              >
                Remover
              </button>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
