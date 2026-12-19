from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.base import Base
from app.models.entities import (
    ActivityType,
    ConsumerUnit,
    ExternalIdentifier,
    ProductionCycle,
    ProductionDomain,
    ProductionStructure,
    StructureStatus,
    StructureType,
    StructureTypeCatalog,
    User,
    UserRole,
)
from scripts.anonymize_coop import synthetic_valid_cpf
from scripts.etl_raw_to_anon import _excel_date_to_iso, map_mtech_structure_type


def test_mtech_structure_type_mapping_and_dates():
    assert map_mtech_structure_type("Isotermico") == "ISOPAINEL"
    assert map_mtech_structure_type("Climatizado") == "FECHADO"
    assert map_mtech_structure_type("Convencional") == "CORTINA"
    assert _excel_date_to_iso("16/12/2026") == "2026-12-16"
    assert _excel_date_to_iso("2026-12-01") == "2026-12-01"
    assert _excel_date_to_iso("46372") == "2026-12-16"


async def test_agnostic_catalog_cycles_and_external_ids():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        domain = ProductionDomain(
            code="DAIRY", name="Bovinocultura de Leite", default_load_unit="LITERS"
        )
        db.add(domain)
        await db.flush()
        st = StructureTypeCatalog(
            domain_id=domain.id,
            code="TANQUE_RESFRIAMENTO",
            name="Tanque de Resfriamento",
            base_weight=70.0,
        )
        user = User(
            cpf=synthetic_valid_cpf("v11-user", "pytest-salt"),
            full_name="Produtor Teste",
            phone="00000000000",
            password_hash="hash",
            role=UserRole.PRODUTOR,
        )
        db.add_all([st, user])
        await db.flush()
        unit = ConsumerUnit(user_id=user.id, uc_code="UC-V11", property_name="Sitio Leite")
        db.add(unit)
        await db.flush()
        struct = ProductionStructure(
            consumer_unit_id=unit.id,
            activity_type=ActivityType.AVICULTURA,
            structure_type=StructureType.ISOPAINEL,
            status=StructureStatus.ATIVO,
        )
        db.add(struct)
        await db.flush()
        db.add(
            ProductionCycle(
                production_structure_id=struct.id,
                cycle_code="LOTE-2026-9",
                started_at=date(2026, 12, 1),
                load_value=31000.0,
                load_unit="BIRDS",
                status="OPEN",
            )
        )
        db.add(
            ExternalIdentifier(
                source_system="MTECH",
                entity_type="ASSET",
                entity_id=struct.id,
                external_key="MT-9988",
            )
        )
        await db.commit()

        cycles = (await db.execute(select(ProductionCycle))).scalars().all()
        ext_ids = (await db.execute(select(ExternalIdentifier))).scalars().all()
        assert len(cycles) == 1
        assert cycles[0].load_unit == "BIRDS"
        assert len(ext_ids) == 1
        assert ext_ids[0].source_system == "MTECH"

    await engine.dispose()
