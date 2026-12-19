import "leaflet/dist/leaflet.css";
import L from "leaflet";
import { useEffect, useRef } from "react";
import type { ElectricalAsset, GeoPoint, OutageCluster } from "../../types";

export interface MapFocusTarget {
  lat: number;
  lng: number;
  zoom?: number;
  ucCode?: string;
  key: number;
}

interface PropertyMapProps {
  points: GeoPoint[];
  clusters: OutageCluster[];
  assets?: ElectricalAsset[];
  focusTarget?: MapFocusTarget | null;
  fullscreen?: boolean;
  onToggleFullscreen?: () => void;
}

const ASSET_SHORT: Record<ElectricalAsset["asset_type"], string> = {
  FEEDER: "A",
  RECLOSER: "R",
  FUSE_SWITCH: "C",
  TRANSFORMER: "T"
};

function buildAssetIcon(asset: ElectricalAsset): L.DivIcon {
  const short = ASSET_SHORT[asset.asset_type] || "P";
  return L.divIcon({
    className: "cerpa-marker-asset",
    html: `<div style="width:24px;height:24px;border-radius:6px;background:#3730a3;color:#fff;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:800;border:2px solid #e0e7ff;box-shadow:0 1px 5px rgba(0,0,0,0.4);">${short}</div>`,
    iconSize: [24, 24],
    iconAnchor: [12, 12]
  });
}

function buildCriticalityIcon(pt: GeoPoint): L.DivIcon {
  if (pt.has_active_outage) {
    return L.divIcon({
      className: "cerpa-marker-outage",
      html: `<div style="width:28px;height:28px;border-radius:9999px;background:#dc2626;color:#fff;display:flex;align-items:center;justify-content:center;font-size:14px;font-weight:700;border:2px solid #7f1d1d;box-shadow:0 0 0 5px rgba(220,38,38,0.28);">⚡</div>`,
      iconSize: [28, 28],
      iconAnchor: [14, 14]
    });
  }
  const bg =
    pt.criticality_score >= 70
      ? "#ea580c"
      : pt.criticality_score >= 40
        ? "#d97706"
        : "#059669";
  const label = pt.criticality_score >= 70 ? "!" : "•";
  const size = pt.criticality_score >= 70 ? 22 : 16;
  return L.divIcon({
    className: "cerpa-marker",
    html: `<div style="width:${size}px;height:${size}px;border-radius:9999px;background:${bg};color:#fff;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:800;border:2px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,0.35);">${label}</div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2]
  });
}

const GEN_LABEL: Record<string, string> = {
  NONE: "Sem gerador",
  MANUAL: "Gerador manual",
  AUTO: "Gerador QTA"
};

export default function PropertyMap({
  points,
  clusters,
  assets = [],
  focusTarget,
  fullscreen = false,
  onToggleFullscreen
}: PropertyMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.LayerGroup | null>(null);
  const markersByUcRef = useRef<Map<string, L.Marker>>(new Map());

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      center: [-24.28, -53.84],
      zoom: 9,
      preferCanvas: true
    });
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap",
      maxZoom: 18
    }).addTo(map);
    layerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      layerRef.current = null;
      markersByUcRef.current.clear();
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const timer = window.setTimeout(() => map.invalidateSize(), 120);
    return () => window.clearTimeout(timer);
  }, [fullscreen]);

  useEffect(() => {
    const map = mapRef.current;
    const layer = layerRef.current;
    if (!map || !layer) return;

    layer.clearLayers();
    markersByUcRef.current.clear();
    const bounds: [number, number][] = [];

    for (const pt of points) {
      bounds.push([pt.latitude, pt.longitude]);
      const marker = L.marker([pt.latitude, pt.longitude], {
        icon: buildCriticalityIcon(pt),
        zIndexOffset: pt.has_active_outage ? 1000 : pt.criticality_score >= 70 ? 500 : 0
      });
      marker.bindTooltip(
        `${pt.uc_code} • ${pt.criticality_score.toFixed(0)} pts${pt.has_active_outage ? " ⚡" : ""}`,
        { direction: "top", offset: [0, -10] }
      );
      marker.bindPopup(
        `<div style="font-size:12px;line-height:1.45;min-width:190px">
          <strong style="font-size:13px">${pt.property_name}</strong><br/>
          <span><strong>UC:</strong> ${pt.uc_code}</span><br/>
          <span><strong>Região/Alim.:</strong> ${pt.region_feeder || "Não informado"}</span><br/>
          <span><strong>Gerador:</strong> ${GEN_LABEL[pt.has_generator] || pt.has_generator}</span><br/>
          <span><strong>Criticidade:</strong> ${pt.criticality_score.toFixed(0)} pts</span>
          ${pt.has_active_outage ? "<br/><strong style='color:#dc2626'>⚡ SEM ENERGIA (chamado aberto)</strong>" : ""}
        </div>`
      );
      marker.addTo(layer);
      markersByUcRef.current.set(pt.uc_code, marker);
    }

    for (const cluster of clusters) {
      if (cluster.center_lat !== null && cluster.center_lng !== null) {
        L.circle([cluster.center_lat, cluster.center_lng], {
          radius: 3000,
          color: "#dc2626",
          fillColor: "#ef4444",
          fillOpacity: 0.12,
          weight: 2,
          dashArray: "6 4"
        })
          .bindTooltip(`${cluster.reason} (${cluster.outage_count} UCs)`, { sticky: true })
          .addTo(layer);
      }
    }

    for (const asset of assets) {
      if (asset.latitude !== null && asset.longitude !== null) {
        L.marker([asset.latitude, asset.longitude], {
          icon: buildAssetIcon(asset),
          zIndexOffset: 750
        })
          .bindTooltip(`POI: ${asset.code} (${asset.asset_type})`, { direction: "top" })
          .bindPopup(
            `<div style="font-size:12px;line-height:1.4">
              <strong>🔌 ${asset.code} — ${asset.name}</strong><br/>
              Tipo: ${asset.asset_type}<br/>
              Coord: ${asset.latitude.toFixed(3)}, ${asset.longitude.toFixed(3)}
            </div>`
          )
          .addTo(layer);
      }
    }

    if (bounds.length > 0 && !focusTarget) {
      map.fitBounds(bounds, { padding: [24, 24], maxZoom: 14 });
    }
  }, [points, clusters, assets, focusTarget]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !focusTarget) return;
    map.flyTo([focusTarget.lat, focusTarget.lng], focusTarget.zoom ?? 14, { duration: 0.6 });
    if (focusTarget.ucCode) {
      const targetMarker = markersByUcRef.current.get(focusTarget.ucCode);
      if (targetMarker) {
        window.setTimeout(() => targetMarker.openPopup(), 450);
      }
    }
  }, [focusTarget]);

  const handleResetView = () => {
    const map = mapRef.current;
    if (!map || points.length === 0) return;
    map.fitBounds(
      points.map((p) => [p.latitude, p.longitude] as [number, number]),
      { padding: [24, 24], maxZoom: 14 }
    );
  };

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-slate-200">
      <div className="relative flex-1">
        <div
          ref={containerRef}
          className={fullscreen ? "h-[calc(100vh-140px)] min-h-[420px] w-full" : "h-[430px] w-full"}
        />
        <div className="absolute right-3 top-3 z-[400] flex gap-2">
          <button
            type="button"
            onClick={handleResetView}
            className="rounded-lg bg-white/95 px-2.5 py-1.5 text-xs font-semibold text-slate-700 shadow ring-1 ring-slate-300 hover:bg-white"
          >
            Centralizar
          </button>
          {onToggleFullscreen && (
            <button
              type="button"
              onClick={onToggleFullscreen}
              className="rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white shadow hover:bg-teal-800"
            >
              {fullscreen ? "← Voltar ao normal" : "⛶ Ampliar mapa"}
            </button>
          )}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-3 border-t border-slate-100 px-3 py-2 text-[11px] text-slate-600">
        <span className="inline-flex items-center gap-1">
          <span className="inline-flex h-4 w-4 items-center justify-center rounded-full bg-red-600 text-[9px] text-white">
            ⚡
          </span>{" "}
          Queda ativa
        </span>
        <span className="inline-flex items-center gap-1">
          <span className="inline-flex h-3.5 w-3.5 items-center justify-center rounded-full bg-orange-600 text-[9px] font-bold text-white">
            !
          </span>{" "}
          Crítica (≥70)
        </span>
        <span className="inline-flex items-center gap-1">
          <span className="h-3 w-3 rounded-full bg-amber-600" /> Média (40–69)
        </span>
        <span className="inline-flex items-center gap-1">
          <span className="h-3 w-3 rounded-full bg-emerald-600" /> Baixa (&lt;40)
        </span>
        <span className="inline-flex items-center gap-1">
          <span className="inline-flex h-3.5 w-3.5 items-center justify-center rounded bg-indigo-800 text-[8px] font-bold text-white">
            R
          </span>{" "}
          POI elétrico
        </span>
        <span className="ml-auto font-medium text-slate-500">
          {points.length} propriedades visíveis
        </span>
      </div>
    </div>
  );
}
