"""Geospatial & electrical asset routes using Haversine (zero PostGIS requirement)."""

from datetime import UTC

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import record_audit
from app.core.rbac import require_roles
from app.db.session import get_db
from app.models.entities import (
    ConsumerUnit,
    ElectricalAsset,
    OutageReport,
    OutageStatus,
    SystemSetting,
    User,
    UserRole,
)
from app.schemas.api import (
    ElectricalAssetCreate,
    ElectricalAssetOut,
    GeoClustersResponse,
    GeoPointOut,
    OutageClusterOut,
)
from app.services.criticality_engine import (
    calculate_structure_criticality,
    calculate_unit_max_criticality,
)
from app.services.outage_clustering import (
    ActiveOutagePoint,
    ElectricalPoi,
    detect_outage_clusters,
)
from app.services.settings_service import load_runtime_scoring_params, load_weights_map

router = APIRouter(prefix="/geo", tags=["geo"])


@router.get("/clusters", response_model=GeoClustersResponse)
async def get_geo_clusters(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_roles([UserRole.OPERADOR_CERPA, UserRole.ADMIN_COOP])),
) -> GeoClustersResponse:
    settings_rows = (await db.execute(select(SystemSetting))).scalars().all()
    cfg = {r.key: r.value_json for r in settings_rows}
    min_outages = int(cfg.get("cluster_min_outages", 3))
    radius_km = float(cfg.get("cluster_radius_km", 3.0))
    window_minutes = int(cfg.get("cluster_window_minutes", 60))

    units = (
        await db.execute(select(ConsumerUnit).options(selectinload(ConsumerUnit.structures)))
    ).scalars().all()
    active_outages = (
        await db.execute(
            select(OutageReport).where(
                OutageReport.status.in_([OutageStatus.OPEN, OutageStatus.DISPATCHED])
            )
        )
    ).scalars().all()
    outage_by_unit = {o.consumer_unit_id: o for o in active_outages}

    weights_map = await load_weights_map(db)
    _, outage_bonus, multipliers = await load_runtime_scoring_params(db)

    points: list[GeoPointOut] = []
    cluster_inputs: list[ActiveOutagePoint] = []

    for unit in units:
        outage = outage_by_unit.get(unit.id)
        scores = []
        for s in unit.structures:
            weight_entry = weights_map.get((s.activity_type, s.structure_type), (None, {}))
            scores.append(
                calculate_structure_criticality(
                    activity_type=s.activity_type,
                    structure_type=s.structure_type,
                    status=s.status,
                    housing_date=s.housing_date,
                    has_generator=unit.has_generator,
                    base_weight_override=weight_entry[0],
                    age_rules=weight_entry[1],
                    generator_multipliers=multipliers,
                    has_active_outage=outage is not None,
                    outage_bonus=outage_bonus,
                ).score
            )
        unit_score = calculate_unit_max_criticality(scores)
        total_animals = sum(s.animal_count or 0 for s in unit.structures)

        if unit.latitude is not None and unit.longitude is not None:
            points.append(
                GeoPointOut(
                    consumer_unit_id=unit.id,
                    uc_code=unit.uc_code,
                    property_name=unit.property_name,
                    region_feeder=unit.region_feeder,
                    latitude=unit.latitude,
                    longitude=unit.longitude,
                    criticality_score=unit_score,
                    has_active_outage=outage is not None,
                    has_generator=unit.has_generator,
                )
            )

        if outage is not None:
            reported_at = (
                outage.reported_at
                if outage.reported_at.tzinfo is not None
                else outage.reported_at.replace(tzinfo=UTC)
            )
            cluster_inputs.append(
                ActiveOutagePoint(
                    outage_id=outage.id,
                    consumer_unit_id=unit.id,
                    uc_code=unit.uc_code,
                    property_name=unit.property_name,
                    region_feeder=unit.region_feeder,
                    latitude=unit.latitude,
                    longitude=unit.longitude,
                    criticality_score=unit_score,
                    total_animals=total_animals,
                    reported_at=reported_at,
                )
            )

    assets = (
        await db.execute(select(ElectricalAsset).order_by(ElectricalAsset.code))
    ).scalars().all()
    pois = [
        ElectricalPoi(
            code=a.code,
            asset_type=a.asset_type.value,
            name=a.name,
            latitude=a.latitude,
            longitude=a.longitude,
        )
        for a in assets
        if a.latitude is not None and a.longitude is not None
    ]

    clusters = detect_outage_clusters(
        cluster_inputs,
        min_outages=min_outages,
        radius_km=radius_km,
        window_minutes=window_minutes,
        electrical_pois=pois,
    )

    return GeoClustersResponse(
        min_outages=min_outages,
        radius_km=radius_km,
        window_minutes=window_minutes,
        clusters=[
            OutageClusterOut(
                cluster_id=c.cluster_id,
                reason=c.reason,
                region_feeder=c.region_feeder,
                outage_count=c.outage_count,
                max_criticality=c.max_criticality,
                total_animals_at_risk=c.total_animals_at_risk,
                center_lat=c.center_lat,
                center_lng=c.center_lng,
                uc_codes=c.uc_codes,
                outage_ids=c.outage_ids,
                nearest_asset_code=c.nearest_asset_code,
                nearest_asset_type=c.nearest_asset_type,
                nearest_asset_name=c.nearest_asset_name,
                nearest_asset_distance_km=c.nearest_asset_distance_km,
            )
            for c in clusters
        ],
        points=points,
        assets=[ElectricalAssetOut.model_validate(a) for a in assets],
    )


@router.get("/assets", response_model=list[ElectricalAssetOut])
async def list_electrical_assets(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_roles([UserRole.OPERADOR_CERPA, UserRole.ADMIN_COOP])),
) -> list[ElectricalAssetOut]:
    rows = (
        await db.execute(select(ElectricalAsset).order_by(ElectricalAsset.code))
    ).scalars().all()
    return [ElectricalAssetOut.model_validate(r) for r in rows]


@router.post("/assets", response_model=ElectricalAssetOut, status_code=status.HTTP_201_CREATED)
async def create_or_update_asset(
    payload: ElectricalAssetCreate,
    db: AsyncSession = Depends(get_db),
    admin_user: User = Depends(require_roles([UserRole.ADMIN_COOP])),
) -> ElectricalAssetOut:
    code = payload.code.strip()
    existing = (
        await db.execute(select(ElectricalAsset).where(ElectricalAsset.code == code))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe ativo elétrico com este código.",
        )

    asset = ElectricalAsset(
        asset_type=payload.asset_type,
        code=payload.code.strip(),
        name=payload.name.strip(),
        parent_asset_id=payload.parent_asset_id,
        latitude=payload.latitude,
        longitude=payload.longitude,
        geometry_json=payload.geometry_json,
    )
    db.add(asset)
    await db.flush()
    await record_audit(
        db,
        actor_user_id=admin_user.id,
        action="ELECTRICAL_ASSET_CREATED",
        resource_type="electrical_asset",
        resource_id=asset.id,
        details={"code": asset.code, "asset_type": asset.asset_type.value},
    )
    await db.commit()
    await db.refresh(asset)
    return ElectricalAssetOut.model_validate(asset)


@router.delete("/assets/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_electrical_asset(
    asset_id: int,
    db: AsyncSession = Depends(get_db),
    admin_user: User = Depends(require_roles([UserRole.ADMIN_COOP])),
) -> None:
    asset = (
        await db.execute(select(ElectricalAsset).where(ElectricalAsset.id == asset_id))
    ).scalar_one_or_none()
    if asset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ativo elétrico não encontrado.",
        )
    await db.delete(asset)
    await record_audit(
        db,
        actor_user_id=admin_user.id,
        action="ELECTRICAL_ASSET_DELETED",
        resource_type="electrical_asset",
        resource_id=asset_id,
        details={"code": asset.code},
    )
    await db.commit()
