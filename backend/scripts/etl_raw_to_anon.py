"""Stdlib + Faker ETL to merge MTech + Agrocenter raw exports into an anonymized CSV.

- Recovers quoted GPS rows in aviarios.csv ("id,name,lat,lon",type)
- Matches Agrocenter <-> MTech <-> Geo by normalized numeric structure key
- Uses Faker (pt_BR) with deterministic seed to generate realistic synthetic UCs
- Never prints or exports producer names, real CPFs, phones, emails or street addresses.

Usage:
    export ANON_SALT="random-secret-phrase"
    python3 -m scripts.etl_raw_to_anon --raw-dir data/raw --output data/private/coop_merged_anon.csv
"""

import argparse
import csv
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, timedelta
from pathlib import Path

from scripts.anonymize_coop import _hmac_token, synthetic_valid_cpf

_NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}


def _digit_key(val: str | None) -> str:
    digits = re.sub(r"\D", "", val or "")
    return digits.lstrip("0") or digits


def _excel_date_to_iso(raw: str | None) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    if re.match(r"^\d{4}-\d{2}-\d{2}", text):
        return text[:10]
    m = re.match(r"^(\d{2})/(\d{2})/(\d{4})$", text)
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    try:
        serial = float(text)
        if 20000 < serial < 80000:
            return (date(1899, 12, 30) + timedelta(days=int(serial))).isoformat()
    except ValueError:
        pass
    return ""


def map_mtech_structure_type(raw_desc: str | None) -> str:
    d = (raw_desc or "").strip().upper()
    if "ISO" in d or "DARK" in d:
        return "ISOPAINEL"
    if "CLIM" in d or "FECH" in d:
        return "FECHADO"
    return "CORTINA"


def read_xlsx_sheet(path: Path, sheet_name: str | None = None) -> list[dict[str, str]]:
    with zipfile.ZipFile(path) as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", _NS):
                shared.append("".join(t.text or "" for t in si.findall(".//m:t", _NS)))

        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        rel_map = {r.attrib["Id"]: r.attrib["Target"] for r in rels}

        target_file = None
        for sh in wb.findall(".//m:sheet", _NS):
            if sheet_name is None or sh.attrib.get("name") == sheet_name:
                rid = sh.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
                t = rel_map[rid].lstrip("/")
                target_file = t if t.startswith("xl/") else "xl/" + t
                break
        if target_file is None:
            return []

        sroot = ET.fromstring(z.read(target_file))
        rows = sroot.findall(".//m:sheetData/m:row", _NS)
        if not rows:
            return []

        def col_idx(ref: str) -> int:
            idx = 0
            for ch in ref:
                if ch.isalpha():
                    idx = idx * 26 + (ord(ch.upper()) - ord("A") + 1)
                else:
                    break
            return idx - 1

        def cell_val(c) -> str:
            t = c.attrib.get("t")
            v = c.find("m:v", _NS)
            is_el = c.find("m:is", _NS)
            if t == "s" and v is not None and v.text is not None:
                return shared[int(v.text)]
            if t == "inlineStr" and is_el is not None:
                return "".join(x.text or "" for x in is_el.findall(".//m:t", _NS))
            return v.text if (v is not None and v.text is not None) else ""

        headers = {col_idx(c.attrib["r"]): cell_val(c).strip() for c in rows[0].findall("m:c", _NS)}
        out: list[dict[str, str]] = []
        for r in rows[1:]:
            row_map = {col_idx(c.attrib["r"]): cell_val(c).strip() for c in r.findall("m:c", _NS)}
            record = {h: row_map.get(i, "") for i, h in headers.items() if h}
            if any(record.values()):
                out.append(record)
        return out


def sanitize_region_coord(raw: str | None, *, is_lat: bool) -> str:
    """Normalize common spreadsheet typos (missing minus sign or decimal point) for PR/MS."""
    text = (raw or "").strip().replace(",", ".")
    if not text:
        return ""
    try:
        val = float(text)
    except ValueError:
        return ""
    while abs(val) > (90.0 if is_lat else 180.0):
        val /= 10.0
    if is_lat and 20.0 <= val <= 28.0:
        val = -val
    if not is_lat and 48.0 <= val <= 58.0:
        val = -val
    if is_lat and not (-28.0 <= val <= -20.0):
        return ""
    if not is_lat and not (-58.0 <= val <= -48.0):
        return ""
    return f"{round(val, 3):.3f}"


def parse_geo_line(raw_line: str) -> tuple[str, str, str, str] | None:
    """Parse quoted lines like '"999,NAME,-24.28123,-53.84123",TIPO'."""
    cleaned = raw_line.strip().replace('"', "")
    parts = [p.strip() for p in cleaned.split(",")]
    if len(parts) < 4:
        return None
    key = _digit_key(parts[0])
    lat = sanitize_region_coord(parts[2], is_lat=True)
    lng = sanitize_region_coord(parts[3], is_lat=False)
    tipo = parts[4] if len(parts) > 4 else ""
    if not key or not lat or not lng:
        return None
    return key, lat, lng, tipo


def load_geo_csv(csv_path: Path) -> dict[str, tuple[str, str, str]]:
    coords: dict[str, tuple[str, str, str]] = {}
    with csv_path.open("r", encoding="utf-8-sig", errors="replace") as fin:
        next(fin, None)
        for line in fin:
            parsed = parse_geo_line(line)
            if parsed is not None:
                key, lat, lng, tipo = parsed
                coords[key] = (lat, lng, tipo)
    return coords


def _build_faker_helpers(salt: str):
    try:
        from faker import Faker

        fake = Faker("pt_BR")
        fake.seed_instance(int(_hmac_token(salt, "faker-seed", length=8), 16))
        used_ucs: set[str] = set()

        def next_uc() -> str:
            while True:
                code = f"UC-{fake.numerify(text='########')}"
                if code not in used_ucs:
                    used_ucs.add(code)
                    return code

        def next_property_name(token: str) -> str:
            prefix = fake.random_element(elements=("Sitio", "Chacara", "Granja", "Fazenda"))
            return f"{prefix} {fake.last_name()} {token[:3]}"

        return next_uc, next_property_name
    except ImportError:
        return (
            lambda: f"UC-{_hmac_token(str(os.urandom(8)), salt, length=8)}",
            lambda token: f"Propriedade {token}",
        )


def run_etl(raw_dir: Path, output_path: Path, salt: str) -> dict[str, int]:
    agro_xlsx = next((raw_dir / "Agrocenter_ExtracaoAdmnistrativa").glob("*.xlsx"), None)
    mtech_xlsx = next((raw_dir / "Mtech_DadosCadastrais").glob("*.xlsx"), None)
    geo_csv = next((raw_dir / "Mtech_Coordenadas").glob("*.csv"), None)

    coords_by_key = load_geo_csv(geo_csv) if geo_csv else {}

    mtech_by_key: dict[str, dict[str, str]] = {}
    if mtech_xlsx:
        for row in read_xlsx_sheet(mtech_xlsx):
            k = _digit_key(row.get("Aviário"))
            if k:
                mtech_by_key[k] = row

    latest_lot_by_key: dict[str, tuple[str, str]] = {}
    agro_aviarios: list[dict[str, str]] = []
    if agro_xlsx:
        agro_aviarios = read_xlsx_sheet(agro_xlsx, "Aviários")
        for lot in read_xlsx_sheet(agro_xlsx, "Lotes"):
            k = _digit_key(lot.get("Aviário"))
            hdate = _excel_date_to_iso(lot.get("Data de Alojamento"))
            qty = (lot.get("Quantidade Alojada") or "").strip().split(".")[0]
            if not k or not hdate:
                continue
            prev = latest_lot_by_key.get(k)
            if prev is None or hdate > prev[0]:
                latest_lot_by_key[k] = (hdate, qty)

    next_uc, next_property_name = _build_faker_helpers(salt)
    uc_by_farm: dict[str, str] = {}
    prop_by_farm: dict[str, str] = {}
    output_rows: list[dict[str, str]] = []
    seen_struct_keys: set[str] = set()
    matched_mtech = 0
    matched_geo = 0
    with_housing = 0

    for av in agro_aviarios:
        struct_raw = av.get("Nome do aviário") or av.get("Id do aviário") or ""
        k = _digit_key(struct_raw)
        if not k or k in seen_struct_keys:
            continue
        seen_struct_keys.add(k)

        producer_raw = av.get("Id produtor responsável") or av.get("Produtor responsável") or k
        farm_raw = av.get("Fazenda") or producer_raw
        token = _hmac_token(producer_raw, salt)
        struct_token = _hmac_token(f"S:{av.get('Id do aviário') or struct_raw}", salt, length=10)

        if farm_raw not in uc_by_farm:
            uc_by_farm[farm_raw] = next_uc()
            prop_by_farm[farm_raw] = next_property_name(token)

        mtech = mtech_by_key.get(k)
        geo_entry = coords_by_key.get(k)
        if mtech:
            matched_mtech += 1
        raw_type_desc = (
            (mtech.get("Tipo Aviário Descrição") if mtech else "")
            or (geo_entry[2] if geo_entry else "")
        )
        stype = map_mtech_structure_type(raw_type_desc)
        region = (
            (mtech.get("Cidade") or mtech.get("Nome Distrito") or mtech.get("Distrito") or "")
            if mtech
            else ""
        )

        lat = sanitize_region_coord(av.get("Latitude"), is_lat=True)
        lng = sanitize_region_coord(av.get("Longitude"), is_lat=False)
        if (not lat or not lng) and geo_entry:
            lat, lng = geo_entry[0], geo_entry[1]
        if lat and lng:
            matched_geo += 1

        lot_info = latest_lot_by_key.get(k)
        housing_date = lot_info[0] if lot_info else ""
        animal_count = lot_info[1] if lot_info else ""
        if not animal_count and mtech and (mtech.get("Cap Aloj") or "").strip():
            animal_count = mtech["Cap Aloj"].strip().split(".")[0]
        if housing_date:
            with_housing += 1

        output_rows.append(
            {
                "external_id": f"ANON-{token}",
                "structure_external_id": f"AVI-{struct_token}",
                "cpf_anon": synthetic_valid_cpf(producer_raw, salt),
                "full_name": f"Produtor Anonimo {token}",
                "uc_code": uc_by_farm[farm_raw],
                "property_name": prop_by_farm[farm_raw],
                "region_feeder": region[:80],
                "latitude": lat,
                "longitude": lng,
                "has_generator": "NONE",
                "label": f"Aviario {struct_token[:4]}",
                "activity_type": "AVICULTURA",
                "structure_type": stype,
                "status": "ATIVO" if housing_date else "VAZIO_SANITARIO",
                "housing_date": housing_date,
                "animal_count": animal_count if animal_count.isdigit() else "",
            }
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "external_id",
        "structure_external_id",
        "cpf_anon",
        "full_name",
        "uc_code",
        "property_name",
        "region_feeder",
        "latitude",
        "longitude",
        "has_generator",
        "label",
        "activity_type",
        "structure_type",
        "status",
        "housing_date",
        "animal_count",
    ]
    with output_path.open("w", encoding="utf-8", newline="") as fout:
        writer = csv.DictWriter(fout, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(output_rows)

    return {
        "exported_rows": len(output_rows),
        "unique_ucs_faker": len(uc_by_farm),
        "matched_mtech": matched_mtech,
        "matched_geo": matched_geo,
        "with_housing_date": with_housing,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Merge and anonymize raw MTech/Agrocenter data.")
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw"))
    parser.add_argument("--output", type=Path, default=Path("data/private/coop_merged_anon.csv"))
    args = parser.parse_args()

    salt = os.environ.get("ANON_SALT", "")
    if len(salt) < 8:
        raise SystemExit("Defina ANON_SALT com pelo menos 8 caracteres antes de executar.")

    stats = run_etl(args.raw_dir, args.output, salt)
    print(f"ETL anonimizado concluido em {args.output}: {stats}")


if __name__ == "__main__":
    main()
