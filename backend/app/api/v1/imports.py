"""ADMIN_COOP CSV importer for anonymized cooperative datasets (v0.2).

Accepts plain UTF-8 CSV bodies (no multipart/python-multipart dependency needed)
and rejects un-anonymized PII columns before writing anything to the database.
"""

import csv
import io
import secrets
from datetime import date

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.rbac import require_roles
from app.core.security import hash_password, is_valid_cpf, normalize_cpf
from app.db.session import get_db
from app.models.entities import (
    ActivityType,
    ConsumerUnit,
    GeneratorType,
    ProductionStructure,
    StructureStatus,
    StructureType,
    SystemSetting,
    User,
    UserRole,
)
from app.schemas.api import (
    CsvImportCommitResult,
    CsvImportErrorRow,
    CsvImportPreviewResult,
)

router = APIRouter(
    prefix="/admin/imports",
    tags=["admin-imports"],
    dependencies=[Depends(require_roles([UserRole.ADMIN_COOP]))],
)

_FORBIDDEN_PII_COLUMNS = {"email", "endereco", "address", "cpf"}
_REQUIRED_COLUMNS = {"uc_code", "activity_type", "structure_type"}


def _parse_csv(raw_text: str) -> tuple[list[str], list[dict[str, str]]]:
    sample = raw_text[:2048]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(raw_text), delimiter=delimiter)
    headers = [h.strip() for h in (reader.fieldnames or []) if h]
    rows: list[dict[str, str]] = []
    for raw_row in reader:
        cleaned = {
            k.strip(): (v.strip() if isinstance(v, str) else "")
            for k, v in raw_row.items()
            if k is not None
        }
        if any(cleaned.values()):
            rows.append(cleaned)
    return headers, rows


def _validate_row(row: dict[str, str]) -> str | None:
    if not row.get("uc_code"):
        return "uc_code obrigatório."
    raw_cpf = row.get("cpf_anon") or ""
    if not is_valid_cpf(raw_cpf):
        return "cpf_anon inválido (passe o arquivo pelo anonymize_coop.py)."
    try:
        ActivityType(row.get("activity_type", "").upper())
    except ValueError:
        return f"activity_type inválido: {row.get('activity_type')}"
    try:
        StructureType(row.get("structure_type", "").upper())
    except ValueError:
        return f"structure_type inválido: {row.get('structure_type')}"
    if row.get("has_generator"):
        try:
            GeneratorType(row["has_generator"].upper())
        except ValueError:
            return f"has_generator inválido: {row['has_generator']}"
    if row.get("status"):
        try:
            StructureStatus(row["status"].upper())
        except ValueError:
            return f"status inválido: {row['status']}"
    if row.get("housing_date"):
        try:
            date.fromisoformat(row["housing_date"])
        except ValueError:
            return f"housing_date inválida (use YYYY-MM-DD): {row['housing_date']}"
    return None


async def _check_size_limit(db: AsyncSession, raw_text: str) -> None:
    setting = (
        await db.execute(select(SystemSetting).where(SystemSetting.key == "csv_max_upload_bytes"))
    ).scalar_one_or_none()
    max_bytes = int(setting.value_json) if setting is not None else 2097152
    if len(raw_text.encode("utf-8")) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Arquivo CSV excede o limite configurado no sistema.",
        )


@router.post("/preview", response_model=CsvImportPreviewResult)
async def preview_csv_import(
    raw_csv: str = Body(..., media_type="text/plain"),
    db: AsyncSession = Depends(get_db),
) -> CsvImportPreviewResult:
    await _check_size_limit(db, raw_csv)
    headers, rows = _parse_csv(raw_csv)
    header_set = {h.lower() for h in headers}
    pii_found = sorted(header_set & _FORBIDDEN_PII_COLUMNS)

    missing = _REQUIRED_COLUMNS - header_set
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Colunas obrigatórias ausentes: {', '.join(sorted(missing))}",
        )

    errors: list[CsvImportErrorRow] = []
    valid_rows = 0
    for idx, row in enumerate(rows, start=2):
        reason = _validate_row(row)
        if reason:
            errors.append(CsvImportErrorRow(row_number=idx, reason=reason))
        else:
            valid_rows += 1

    return CsvImportPreviewResult(
        total_rows=len(rows),
        valid_rows=valid_rows,
        invalid_rows=len(errors),
        pii_columns_detected=pii_found,
        errors=errors[:50],
    )


@router.post("/commit", response_model=CsvImportCommitResult)
async def commit_csv_import(
    raw_csv: str = Body(..., media_type="text/plain"),
    db: AsyncSession = Depends(get_db),
    admin_user: User = Depends(require_roles([UserRole.ADMIN_COOP])),
) -> CsvImportCommitResult:
    await _check_size_limit(db, raw_csv)
    headers, rows = _parse_csv(raw_csv)
    header_set = {h.lower() for h in headers}
    pii_found = sorted(header_set & _FORBIDDEN_PII_COLUMNS)
    if pii_found:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Colunas PII não anonimizadas detectadas "
                f"({', '.join(pii_found)}). Execute anonymize_coop.py antes."
            ),
        )

    users_created = 0
    units_upserted = 0
    structures_upserted = 0
    skipped = 0

    for row in rows:
        if _validate_row(row):
            skipped += 1
            continue

        cpf = normalize_cpf(row["cpf_anon"])
        user = (await db.execute(select(User).where(User.cpf == cpf))).scalar_one_or_none()
        if user is None:
            user = User(
                cpf=cpf,
                full_name=row.get("full_name") or f"Produtor Anonimo {cpf[-4:]}",
                phone="00000000000",
                # Imported PoC accounts get a random unguessable password until admin resets
                password_hash=hash_password(secrets.token_urlsafe(24)),
                role=UserRole.PRODUTOR,
                is_active=True,
                external_id=row.get("external_id") or None,
            )
            db.add(user)
            await db.flush()
            users_created += 1

        uc_code = row["uc_code"]
        unit = (
            await db.execute(select(ConsumerUnit).where(ConsumerUnit.uc_code == uc_code))
        ).scalar_one_or_none()
        lat = float(row["latitude"]) if row.get("latitude") else None
        lng = float(row["longitude"]) if row.get("longitude") else None
        gen = GeneratorType((row.get("has_generator") or "NONE").upper())
        if unit is None:
            unit = ConsumerUnit(
                user_id=user.id,
                uc_code=uc_code,
                property_name=row.get("property_name") or f"Propriedade {uc_code}",
                region_feeder=row.get("region_feeder") or None,
                latitude=lat,
                longitude=lng,
                has_generator=gen,
                external_id=row.get("external_id") or None,
            )
            db.add(unit)
            await db.flush()
        else:
            unit.region_feeder = row.get("region_feeder") or unit.region_feeder
            unit.has_generator = gen
            if lat is not None:
                unit.latitude = lat
            if lng is not None:
                unit.longitude = lng
        units_upserted += 1

        activity = ActivityType(row["activity_type"].upper())
        structure_type = StructureType(row["structure_type"].upper())
        status_val = StructureStatus((row.get("status") or "ATIVO").upper())
        housing = date.fromisoformat(row["housing_date"]) if row.get("housing_date") else None
        animal_count = int(row["animal_count"]) if row.get("animal_count") else None
        label = row.get("label") or None
        ext_struct_id = row.get("structure_external_id") or None

        existing_struct = None
        if ext_struct_id:
            existing_struct = (
                await db.execute(
                    select(ProductionStructure).where(
                        ProductionStructure.external_id == ext_struct_id
                    )
                )
            ).scalar_one_or_none()

        if existing_struct is None:
            db.add(
                ProductionStructure(
                    consumer_unit_id=unit.id,
                    label=label,
                    activity_type=activity,
                    structure_type=structure_type,
                    status=status_val,
                    housing_date=housing,
                    animal_count=animal_count,
                    external_id=ext_struct_id,
                )
            )
        else:
            existing_struct.activity_type = activity
            existing_struct.structure_type = structure_type
            existing_struct.status = status_val
            existing_struct.housing_date = housing
            existing_struct.animal_count = animal_count
        structures_upserted += 1

    await record_audit(
        db,
        actor_user_id=admin_user.id,
        action="CSV_IMPORT_COMMITTED",
        resource_type="import",
        details={
            "total_rows": len(rows),
            "users_created": users_created,
            "units_upserted": units_upserted,
            "structures_upserted": structures_upserted,
            "skipped": skipped,
        },
    )
    await db.commit()

    return CsvImportCommitResult(
        total_rows=len(rows),
        users_created=users_created,
        units_upserted=units_upserted,
        structures_upserted=structures_upserted,
        skipped_rows=skipped,
    )
