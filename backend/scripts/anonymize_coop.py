"""CLI utility to anonymize cooperative CSV data before PoC import (LGPD).

Usage:
    export ANON_SALT="random-secret-phrase"
    python3 -m scripts.anonymize_coop --input data/raw/base.csv --output data/private/anon.csv
"""

import argparse
import csv
import hashlib
import hmac
import os
from pathlib import Path


def _hmac_token(value: str, salt: str, length: int = 8) -> str:
    digest = hmac.new(salt.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()
    return digest[:length].upper()


def synthetic_valid_cpf(seed_value: str, salt: str) -> str:
    """Generate a deterministic, synthetically valid 11-digit CPF from a seed value."""
    digest = hmac.new(salt.encode("utf-8"), seed_value.encode("utf-8"), hashlib.sha256).digest()
    digits = [b % 10 for b in digest[:9]]
    if len(set(digits)) == 1:
        digits[0] = (digits[0] + 1) % 10

    for check_pos in (9, 10):
        total = sum(digits[i] * (check_pos + 1 - i) for i in range(check_pos))
        check = (total * 10) % 11
        digits.append(0 if check == 10 else check)
    return "".join(str(d) for d in digits)


def round_coord(raw: str | None, decimals: int = 3) -> str:
    if not raw or not raw.strip():
        return ""
    try:
        return f"{round(float(raw.strip().replace(',', '.')), decimals):.{decimals}f}"
    except ValueError:
        return ""


def anonymize_row(
    row: dict[str, str],
    salt: str,
    hash_uc: bool = False,
    default_activity: str | None = None,
) -> dict[str, str]:
    raw_id = (
        row.get("external_id")
        or row.get("id_produtor_origem")
        or row.get("COD_INTEGRADO")
        or row.get("id_produtor")
        or row.get("cpf")
        or "unknown"
    )
    token = _hmac_token(raw_id, salt)

    out = dict(row)
    if default_activity and not out.get("activity_type"):
        out["activity_type"] = default_activity.upper()
    if "cpf" in out or "cpf_anon" not in out:
        out["cpf_anon"] = synthetic_valid_cpf(raw_id, salt)
        out.pop("cpf", None)
    out["external_id"] = f"ANON-{token}"
    out["full_name"] = f"Produtor Anonimo {token}"
    out["phone"] = "00000000000"
    out.pop("endereco", None)
    out.pop("address", None)
    out.pop("email", None)

    if hash_uc and out.get("uc_code"):
        out["uc_code"] = f"UC-{_hmac_token(out['uc_code'], salt, length=10)}"

    if "latitude" in out:
        out["latitude"] = round_coord(out.get("latitude"))
    if "longitude" in out:
        out["longitude"] = round_coord(out.get("longitude"))

    return out


def anonymize_csv(
    input_path: Path,
    output_path: Path,
    salt: str,
    hash_uc: bool = False,
    default_activity: str | None = None,
) -> int:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with input_path.open("r", encoding="utf-8-sig", newline="") as fin:
        sample = fin.read(2048)
        fin.seek(0)
        dialect = csv.Sniffer().sniff(sample, delimiters=",;")
        reader = csv.DictReader(fin, dialect=dialect)
        rows = [
            anonymize_row(r, salt=salt, hash_uc=hash_uc, default_activity=default_activity)
            for r in reader
        ]

    if not rows:
        return 0

    fieldnames = list(rows[0].keys())
    with output_path.open("w", encoding="utf-8", newline="") as fout:
        writer = csv.DictWriter(fout, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Anonymize cooperative CSV data for PoC.")
    parser.add_argument("--input", required=True, type=Path, help="Input CSV path")
    parser.add_argument("--output", required=True, type=Path, help="Output anonymized CSV path")
    parser.add_argument("--hash-uc", action="store_true", help="Also pseudonymize uc_code")
    parser.add_argument(
        "--default-activity",
        default=None,
        choices=["AVICULTURA", "SUINOCULTURA", "PISCICULTURA"],
        help="Default activity_type when absent (e.g. AVICULTURA for MTech exports)",
    )
    args = parser.parse_args()

    salt = os.environ.get("ANON_SALT", "")
    if len(salt) < 8:
        raise SystemExit("Defina ANON_SALT com pelo menos 8 caracteres antes de executar.")

    count = anonymize_csv(
        args.input,
        args.output,
        salt=salt,
        hash_uc=args.hash_uc,
        default_activity=args.default_activity,
    )
    print(f"Anonimizados {count} registros em {args.output}")


if __name__ == "__main__":
    main()
