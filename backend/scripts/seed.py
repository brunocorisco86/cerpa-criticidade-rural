"""Idempotent bootstrap seed for weights, closed system settings and initial admin.

No credentials are hardcoded: BOOTSTRAP_ADMIN_CPF and BOOTSTRAP_ADMIN_PASSWORD
must be provided via environment variables on first boot.
"""

import asyncio
import logging

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password, is_valid_cpf, normalize_cpf
from app.db.session import AsyncSessionLocal
from app.models.entities import (
    CriticalityWeight,
    ProductionDomain,
    StructureTypeCatalog,
    SystemSetting,
    User,
    UserRole,
)
from app.services.criticality_engine import DEFAULT_BASE_WEIGHTS
from app.services.settings_service import DEFAULT_SYSTEM_SETTINGS

DEFAULT_DOMAINS: list[tuple[str, str, str, list[tuple[str, str, float]]]] = [
    (
        "POULTRY",
        "Avicultura",
        "BIRDS",
        [
            ("ISOTERMICO", "Isotérmico / Dark House / Isopainel", 78.0),
            ("CLIMATIZADO", "Climatizado / Fechado", 74.0),
            ("CONVENCIONAL", "Convencional / Cortina", 42.0),
        ],
    ),
    (
        "SWINE",
        "Suinocultura",
        "HEADS",
        [
            ("SUINO_FECHADO", "Galpão Fechado / Climatizado", 72.0),
            ("SUINO_CORTINA", "Cortina / Aberto", 40.0),
        ],
    ),
    (
        "AQUACULTURE",
        "Piscicultura",
        "BIOMASS_KG",
        [
            ("REVESTIDO", "Tanque Revestido (Geomembrana)", 80.0),
            ("ESCAVADO", "Tanque Escavado", 48.0),
        ],
    ),
    (
        "DAIRY",
        "Bovinocultura de Leite",
        "LITERS",
        [
            ("TANQUE_RESFRIAMENTO", "Tanque de Resfriamento de Leite", 70.0),
            ("ORDENHA_AUTOMATIZADA", "Ordenha Automatizada / Robotizada", 75.0),
        ],
    ),
    (
        "IRRIGATION",
        "Irrigação",
        "HECTARES",
        [
            ("PIVO_CENTRAL", "Pivô Central", 55.0),
            ("BOMBEAMENTO_ESTUFA", "Bombeamento / Estufa", 62.0),
        ],
    ),
]

logger = logging.getLogger("cerpa.seed")


async def run_seed() -> None:
    settings = get_settings()

    async with AsyncSessionLocal() as db:
        # 1. Seed default criticality weights idempotently
        for (activity, structure), base_weight in DEFAULT_BASE_WEIGHTS.items():
            exists = (
                await db.execute(
                    select(CriticalityWeight).where(
                        CriticalityWeight.activity_type == activity,
                        CriticalityWeight.structure_type == structure,
                    )
                )
            ).scalar_one_or_none()
            if exists is None:
                db.add(
                    CriticalityWeight(
                        activity_type=activity,
                        structure_type=structure,
                        base_weight=base_weight,
                        age_rules_json={},
                    )
                )

        # 2. Seed closed system settings idempotently
        for key, (value, description, is_sensitive) in DEFAULT_SYSTEM_SETTINGS.items():
            exists = (
                await db.execute(select(SystemSetting).where(SystemSetting.key == key))
            ).scalar_one_or_none()
            if exists is None:
                db.add(
                    SystemSetting(
                        key=key,
                        value_json=value,
                        description=description,
                        is_sensitive=is_sensitive,
                    )
                )

        # 2b. Seed domain-agnostic catalog (multi-chain ready)
        for d_code, d_name, load_unit, stypes in DEFAULT_DOMAINS:
            domain = (
                await db.execute(select(ProductionDomain).where(ProductionDomain.code == d_code))
            ).scalar_one_or_none()
            if domain is None:
                domain = ProductionDomain(
                    code=d_code,
                    name=d_name,
                    default_load_unit=load_unit,
                    is_active=True,
                )
                db.add(domain)
                await db.flush()
            for s_code, s_name, s_weight in stypes:
                st = (
                    await db.execute(
                        select(StructureTypeCatalog).where(StructureTypeCatalog.code == s_code)
                    )
                ).scalar_one_or_none()
                if st is None:
                    db.add(
                        StructureTypeCatalog(
                            domain_id=domain.id,
                            code=s_code,
                            name=s_name,
                            base_weight=s_weight,
                            attribute_schema_json={},
                            is_active=True,
                        )
                    )

        # 3. Bootstrap first ADMIN_COOP ONLY when no ADMIN_COOP exists yet.
        # Prevents reusing BOOTSTRAP_ADMIN_PASSWORD after initial provisioning.
        any_admin = (
            await db.execute(select(User.id).where(User.role == UserRole.ADMIN_COOP).limit(1))
        ).scalar_one_or_none()
        if any_admin is not None:
            logger.info("ADMIN_COOP already exists; ignoring BOOTSTRAP_ADMIN_* credentials.")
        elif settings.BOOTSTRAP_ADMIN_CPF and settings.BOOTSTRAP_ADMIN_PASSWORD:
            cpf = normalize_cpf(settings.BOOTSTRAP_ADMIN_CPF)
            if not is_valid_cpf(cpf):
                raise ValueError("BOOTSTRAP_ADMIN_CPF inválido.")
            if settings.is_production and len(settings.BOOTSTRAP_ADMIN_PASSWORD) < 12:
                raise ValueError("BOOTSTRAP_ADMIN_PASSWORD deve ter ao menos 12 caracteres.")
            db.add(
                User(
                    cpf=cpf,
                    full_name=settings.BOOTSTRAP_ADMIN_NAME,
                    phone="",
                    password_hash=hash_password(settings.BOOTSTRAP_ADMIN_PASSWORD),
                    role=UserRole.ADMIN_COOP,
                    is_active=True,
                )
            )
            logger.info(
                "Initial ADMIN_COOP user created. Rotate password and remove "
                "BOOTSTRAP_ADMIN_PASSWORD from .env."
            )
        else:
            logger.info("BOOTSTRAP_ADMIN_* not provided; skipping admin creation.")

        await db.commit()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_seed())
