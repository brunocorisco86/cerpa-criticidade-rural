#!/usr/bin/env bash
# Backup criptografado diário do banco cerpa_db (rodar via cron na VPS).
# Requer BACKUP_PASSPHRASE definida no ambiente (nunca hardcoded).
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/root/backups/cerpa}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
DB_CONTAINER="${DB_CONTAINER:-hermes-db}"
DB_NAME="${DB_NAME:-cerpa_db}"
DB_USER="${DB_USER:-cerpa_user}"

if [ -z "${BACKUP_PASSPHRASE:-}" ]; then
  echo "Erro: defina BACKUP_PASSPHRASE no ambiente antes de executar." >&2
  exit 1
fi

mkdir -p "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${BACKUP_DIR}/cerpa_db_${STAMP}.sql.gz.enc"

docker exec "$DB_CONTAINER" pg_dump -U "$DB_USER" -d "$DB_NAME" \
  | gzip -9 \
  | openssl enc -aes-256-cbc -pbkdf2 -salt -pass env:BACKUP_PASSPHRASE -out "$OUT_FILE"

chmod 600 "$OUT_FILE"
find "$BACKUP_DIR" -name 'cerpa_db_*.sql.gz.enc' -mtime +"$RETENTION_DAYS" -delete
echo "Backup criado: $OUT_FILE"
