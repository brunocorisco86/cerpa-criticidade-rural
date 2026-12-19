"""Pure Haversine outage clustering engine (no PostGIS required).

Groups active power outages by shared feeder/region OR spatial proximity
within a configurable time window to flag likely recloser/feeder trips.
"""

import math
from dataclasses import dataclass
from datetime import datetime

EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return great-circle distance in kilometers between two WGS84 points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_KM * c


@dataclass(frozen=True)
class ActiveOutagePoint:
    outage_id: int
    consumer_unit_id: int
    uc_code: str
    property_name: str
    region_feeder: str | None
    latitude: float | None
    longitude: float | None
    criticality_score: float
    total_animals: int
    reported_at: datetime


@dataclass(frozen=True)
class ElectricalPoi:
    code: str
    asset_type: str
    name: str
    latitude: float
    longitude: float


@dataclass(frozen=True)
class OutageCluster:
    cluster_id: str
    reason: str
    region_feeder: str | None
    outage_count: int
    max_criticality: float
    total_animals_at_risk: int
    center_lat: float | None
    center_lng: float | None
    uc_codes: list[str]
    outage_ids: list[int]
    nearest_asset_code: str | None = None
    nearest_asset_type: str | None = None
    nearest_asset_name: str | None = None
    nearest_asset_distance_km: float | None = None


def find_nearest_poi(
    center_lat: float | None,
    center_lng: float | None,
    pois: list[ElectricalPoi],
) -> tuple[ElectricalPoi | None, float | None]:
    if center_lat is None or center_lng is None or not pois:
        return None, None
    best: ElectricalPoi | None = None
    best_dist: float | None = None
    for poi in pois:
        dist = haversine_km(center_lat, center_lng, poi.latitude, poi.longitude)
        if best_dist is None or dist < best_dist:
            best = poi
            best_dist = dist
    return best, round(best_dist, 2) if best_dist is not None else None


def _build_cluster(
    cluster_id: str,
    reason: str,
    group: list[ActiveOutagePoint],
    pois: list[ElectricalPoi] | None = None,
) -> OutageCluster:
    coords = [
        (p.latitude, p.longitude)
        for p in group
        if p.latitude is not None and p.longitude is not None
    ]
    center_lat = round(sum(c[0] for c in coords) / len(coords), 5) if coords else None
    center_lng = round(sum(c[1] for c in coords) / len(coords), 5) if coords else None
    feeders = {p.region_feeder for p in group if p.region_feeder}
    region = next(iter(feeders)) if len(feeders) == 1 else None
    nearest_poi, nearest_dist = find_nearest_poi(center_lat, center_lng, pois or [])
    return OutageCluster(
        cluster_id=cluster_id,
        reason=reason,
        region_feeder=region,
        outage_count=len(group),
        max_criticality=round(max(p.criticality_score for p in group), 1),
        total_animals_at_risk=sum(p.total_animals for p in group),
        center_lat=center_lat,
        center_lng=center_lng,
        uc_codes=sorted(p.uc_code for p in group),
        outage_ids=sorted(p.outage_id for p in group),
        nearest_asset_code=nearest_poi.code if nearest_poi else None,
        nearest_asset_type=nearest_poi.asset_type if nearest_poi else None,
        nearest_asset_name=nearest_poi.name if nearest_poi else None,
        nearest_asset_distance_km=nearest_dist,
    )


def detect_outage_clusters(
    points: list[ActiveOutagePoint],
    *,
    min_outages: int = 3,
    radius_km: float = 3.0,
    window_minutes: int = 60,
    electrical_pois: list[ElectricalPoi] | None = None,
) -> list[OutageCluster]:
    """Identify feeder-level and proximity-based outage clusters."""
    if len(points) < min_outages:
        return []

    clusters: list[OutageCluster] = []
    clustered_ids: set[int] = set()

    # 1. Group by identical feeder/region within the time window
    by_feeder: dict[str, list[ActiveOutagePoint]] = {}
    for p in points:
        if p.region_feeder:
            key = p.region_feeder.strip().upper()
            by_feeder.setdefault(key, []).append(p)

    for feeder_key, group in sorted(by_feeder.items()):
        if len(group) < min_outages:
            continue
        ordered = sorted(group, key=lambda item: item.reported_at)
        span_minutes = (ordered[-1].reported_at - ordered[0].reported_at).total_seconds() / 60.0
        if span_minutes <= window_minutes:
            clusters.append(
                _build_cluster(
                    f"feeder-{feeder_key}",
                    "Provável abertura de religador/alimentador",
                    ordered,
                    pois=electrical_pois,
                )
            )
            clustered_ids.update(p.outage_id for p in ordered)

    # 2. Haversine spatial clustering for remaining outages with GPS coordinates
    remaining = [
        p
        for p in points
        if p.outage_id not in clustered_ids and p.latitude is not None and p.longitude is not None
    ]
    visited: set[int] = set()
    spatial_idx = 1
    for seed in remaining:
        if seed.outage_id in visited:
            continue
        component: list[ActiveOutagePoint] = []
        queue = [seed]
        visited.add(seed.outage_id)
        while queue:
            current = queue.pop(0)
            component.append(current)
            for candidate in remaining:
                if candidate.outage_id in visited:
                    continue
                dist = haversine_km(
                    current.latitude or 0.0,
                    current.longitude or 0.0,
                    candidate.latitude or 0.0,
                    candidate.longitude or 0.0,
                )
                delta_min = (
                    abs((candidate.reported_at - current.reported_at).total_seconds()) / 60.0
                )
                if dist <= radius_km and delta_min <= window_minutes:
                    visited.add(candidate.outage_id)
                    queue.append(candidate)

        if len(component) >= min_outages:
            clusters.append(
                _build_cluster(
                    f"geo-{spatial_idx}",
                    f"Agrupamento geográfico (raio {radius_km:.1f} km)",
                    component,
                    pois=electrical_pois,
                )
            )
            spatial_idx += 1

    clusters.sort(key=lambda c: (c.outage_count, c.max_criticality), reverse=True)
    return clusters
