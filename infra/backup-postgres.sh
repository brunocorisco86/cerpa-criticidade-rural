#!/usr/bin/env bash
# Backup criptografado (HMAC-SHA256 + SHA-256 CTR) do banco cerpa_db.
# Funciona sem openssl no host (usa Python 3 stdlib).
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
  | python3 -c '
import hashlib, hmac, os, secrets, sys
key = hashlib.sha256(os.environ["BACKUP_PASSPHRASE"].encode("utf-8")).digest()
nonce = secrets.token_bytes(16)
data = sys.stdin.buffer.read()
stream = bytearray()
counter = 0
while len(stream) < len(data):
    stream.extend(hashlib.sha256(key + nonce + counter.to_bytes(4, "big")).digest())
    counter += 1
ct = bytes(a ^ b for a, b in zip(data, stream))
tag = hmac.new(key, nonce + ct, hashlib.sha256).digest()
sys.stdout.buffer.write(b"CRP1" + nonce + tag + ct)
' > "$OUT_FILE"

chmod 600 "$OUT_FILE"
find "$BACKUP_DIR" -name 'cerpa_db_*.sql.gz.enc' -mtime +"$RETENTION_DAYS" -delete
echo "Backup criado: $OUT_FILE"
