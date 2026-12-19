"""Idempotent PoC demo loader: imports anonymized CSV + generates Faker outage reports.

Business rule: outage reports ('chamados') ALWAYS belong to the property/UC
(consumer_unit_id / uc_code), never to an individual structure.

Usage (inside API container or local env with DATABASE_URL):
    python -m scripts.seed_demo_poc --csv /tmp/coop_merged_anon.csv
"""

import argparse
import asyncio
import csv
import secrets
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from faker import Faker
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.security import hash_password, normalize_cpf
from app.db.session import AsyncSessionLocal
from app.models.entities import (
    ActivityType,
    ConsumerUnit,
    GeneratorType,
    OutageReport,
    OutageStatus,
    ProductionStructure,
    StructureStatus,
    StructureType,
    User,
    UserRole,
)
from app.services.criticality_engine import (
    calculate_structure_criticality,
    calculate_unit_max_criticality,
)
from app.services.settings_service import load_runtime_scoring_params, load_weights_map

_DEMO_NOTES = [
    "Queda total de fase na propriedade — exaustores parados.",
    "Oscilação seguida de falta de energia após vento forte.",
    "Sem energia na UC; gerador ainda não acionado.",
    "Energia caiu na entrada do padrão trifásico.",
    "Religador da linha abriu e não voltou.",
    "Propriedade sem energia — aves em fase crítica.",
    "Queda após descarga atmosférica na região.",
]


async def import_anon_csv(db, csv_path: Path) -> tuple[int, int, int]:
    users_created = 0
    units_upserted = 0
    structures_upserted = 0
    with csv_path.open("r", encoding="utf-8", newline="") as fin:
        rows = list(csv.DictReader(fin))

    # Cache users/units by key to keep memory tiny & import super fast
    users_by_cpf = {u.cpf: u for u in (await db.execute(select(User))).scalars().all()}
    units_by_uc = {u.uc_code: u for u in (await db.execute(select(ConsumerUnit))).scalars().all()}
    structs_by_ext = {
        s.external_id: s
        for s in (await db.execute(select(ProductionStructure))).scalars().all()
        if s.external_id
    }
    dummy_hash = hash_password(secrets.token_urlsafe(24))

    for row in rows:
        cpf = normalize_cpf(row.get("cpf_anon") or "")
        if len(cpf) != 11:
            continue
        user = users_by_cpf.get(cpf)
        if user is None:
            user = User(
                cpf=cpf,
                full_name=row.get("full_name") or f"Produtor Anonimo {cpf[-4:]}",
                phone="00000000000",
                password_hash=dummy_hash,
                role=UserRole.PRODUTOR,
                is_active=True,
                external_id=row.get("external_id") or None,
            )
            db.add(user)
            await db.flush()
            users_by_cpf[cpf] = user
            users_created += 1

        uc_code = (row.get("uc_code") or "").strip()
        if not uc_code:
            continue
        lat = float(row["latitude"]) if (row.get("latitude") or "").strip() else None
        lng = float(row["longitude"]) if (row.get("longitude") or "").strip() else None
        gen = GeneratorType((row.get("has_generator") or "NONE").upper())
        unit = units_by_uc.get(uc_code)
        if unit is None:
            unit = ConsumerUnit(
                user_id=user.id,
                uc_code=uc_code,
                property_name=row.get("property_name") or f"Propriedade {uc_code}",
                region_feeder=(row.get("region_feeder") or None),
                latitude=lat,
                longitude=lng,
                has_generator=gen,
                external_id=row.get("external_id") or None,
            )
            db.add(unit)
            await db.flush()
            units_by_uc[uc_code] = unit
            units_upserted += 1

        ext_s = (row.get("structure_external_id") or "").strip() or None
        if ext_s and ext_s in structs_by_ext:
            continue
        housing = date.fromisoformat(row["housing_date"]) if row.get("housing_date") else None
        raw_count = row.get("animal_count") or ""
        animal_count = int(raw_count) if raw_count.isdigit() else None
        struct = ProductionStructure(
            consumer_unit_id=unit.id,
            label=row.get("label") or None,
            activity_type=ActivityType((row.get("activity_type") or "AVICULTURA").upper()),
            structure_type=StructureType((row.get("structure_type") or "CORTINA").upper()),
            status=StructureStatus((row.get("status") or "ATIVO").upper()),
            housing_date=housing,
            animal_count=animal_count,
            external_id=ext_s,
        )
        db.add(struct)
        if ext_s:
            structs_by_ext[ext_s] = struct
        structures_upserted += 1

    await db.commit()
    return users_created, units_upserted, structures_upserted


async def seed_demo_outages(db) -> dict[str, int]:
    # Idempotency: skip if demo outages already exist
    existing = (
        await db.execute(
            select(OutageReport).where(OutageReport.client_event_id.like("demo-poc-%"))
        )
    ).scalars().all()
    if existing:
        return {"skipped_already_seeded": len(existing)}

    fake = Faker("pt_BR")
    fake.seed_instance(20261219)

    units = (
        await db.execute(select(ConsumerUnit).options(selectinload(ConsumerUnit.structures)))
    ).scalars().all()
    weights_map = await load_weights_map(db)
    _, outage_bonus, multipliers = await load_runtime_scoring_params(db)

    def score_unit(u: ConsumerUnit, active: bool) -> float:
        scores = []
        for s in u.structures:
            weight_entry = weights_map.get((s.activity_type, s.structure_type), (None, {}))
            scores.append(
                calculate_structure_criticality(
                    activity_type=s.activity_type,
                    structure_type=s.structure_type,
                    status=s.status,
                    housing_date=s.housing_date,
                    has_generator=u.has_generator,
                    base_weight_override=weight_entry[0],
                    age_rules=weight_entry[1],
                    generator_multipliers=multipliers,
                    has_active_outage=active,
                    outage_bonus=outage_bonus,
                ).score
            )
        return calculate_unit_max_criticality(scores)

    geo_units = [u for u in units if u.latitude is not None and u.longitude is not None]
    if not geo_units:
        return {"open": 0, "dispatched": 0, "resolved": 0}

    # Pick the municipality/region with the most geocoded UCs to form a clear cluster
    top_region, _ = Counter(u.region_feeder for u in geo_units if u.region_feeder).most_common(1)[0]
    cluster_pool = [u for u in geo_units if u.region_feeder == top_region]
    other_pool = [u for u in geo_units if u.region_feeder != top_region]
    other_pool.sort(key=lambda u: score_unit(u, False), reverse=True)

    now = datetime.now(UTC)
    used_active_uc: set[int] = set()
    created_open = 0
    created_dispatched = 0
    created_resolved = 0

    # 1. Cluster of 4 simultaneous OPEN outages on the same feeder/municipality (UC level!)
    for idx, unit in enumerate(cluster_pool[:4]):
        db.add(
            OutageReport(
                consumer_unit_id=unit.id,
                status=OutageStatus.OPEN,
                severity_note=fake.random_element(elements=_DEMO_NOTES),
                criticality_snapshot=score_unit(unit, True),
                reported_at=now - timedelta(minutes=8 + idx * 4),
                client_event_id=f"demo-poc-open-cluster-{idx}",
            )
        )
        used_active_uc.add(unit.id)
        created_open += 1

    # 2. 3 additional high-criticality OPEN outages in other municipalities
    for idx, unit in enumerate([u for u in other_pool if u.id not in used_active_uc][:3]):
        db.add(
            OutageReport(
                consumer_unit_id=unit.id,
                status=OutageStatus.OPEN,
                severity_note=fake.random_element(elements=_DEMO_NOTES),
                criticality_snapshot=score_unit(unit, True),
                reported_at=now - timedelta(minutes=15 + idx * 7),
                client_event_id=f"demo-poc-open-other-{idx}",
            )
        )
        used_active_uc.add(unit.id)
        created_open += 1

    # 3. 2 DISPATCHED outages
    for idx, unit in enumerate([u for u in other_pool if u.id not in used_active_uc][:2]):
        reported = now - timedelta(minutes=42 + idx * 12)
        db.add(
            OutageReport(
                consumer_unit_id=unit.id,
                status=OutageStatus.DISPATCHED,
                severity_note=(
                    f"Equipe em deslocamento — {fake.random_element(elements=_DEMO_NOTES)}"
                ),
                criticality_snapshot=score_unit(unit, True),
                reported_at=reported,
                dispatched_at=reported + timedelta(minutes=9),
                client_event_id=f"demo-poc-dispatched-{idx}",
            )
        )
        used_active_uc.add(unit.id)
        created_dispatched += 1

    # 4. 18 RESOLVED historical outages (for MTTR & recurrence dashboard)
    hist_pool = geo_units[:40]
    for idx in range(18):
        unit = fake.random_element(elements=hist_pool)
        days_ago = fake.random_int(min=1, max=45)
        duration = fake.random_int(min=18, max=145)
        reported = now - timedelta(days=days_ago, hours=fake.random_int(min=0, max=20))
        resolved = reported + timedelta(minutes=duration)
        db.add(
            OutageReport(
                consumer_unit_id=unit.id,
                status=OutageStatus.RESOLVED,
                severity_note=fake.random_element(elements=_DEMO_NOTES),
                criticality_snapshot=score_unit(unit, True),
                reported_at=reported,
                dispatched_at=reported + timedelta(minutes=fake.random_int(min=5, max=20)),
                producer_restored_at=resolved,
                resolved_at=resolved,
                duration_minutes=duration,
                client_event_id=f"demo-poc-resolved-{idx}",
            )
        )
        created_resolved += 1

    await db.commit()
    return {
        "cluster_region": 1,
        "open": created_open,
        "dispatched": created_dispatched,
        "resolved": created_resolved,
    }


async def main_async(csv_path: Path | None) -> None:
    async with AsyncSessionLocal() as db:
        if csv_path and csv_path.exists():
            u_c, uc_c, s_c = await import_anon_csv(db, csv_path)
            print(f"CSV importado: {u_c} usuarios, {uc_c} UCs, {s_c} estruturas")
        stats = await seed_demo_outages(db)
        print(f"Ocorrencias demo (nivel UC/propriedade): {stats}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=Path, default=None)
    args = parser.parse_args()
    asyncio.run(main_async(args.csv))
