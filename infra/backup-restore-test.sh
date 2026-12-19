#!/usr/bin/env bash
# Teste de restauração de backup criptografado em banco temporário descartável.
set -euo pipefail

BACKUP_FILE="${1:-}"
DB_CONTAINER="${DB_CONTAINER:-hermes-db}"
DB_ADMIN_USER="${DB_ADMIN_USER:-postgres}"
TEMP_DB="cerpa_restore_test_$$"

if [ -z "$BACKUP_FILE" ] || [ ! -f "$BACKUP_FILE" ]; then
  echo "Uso: BACKUP_PASSPHRASE=... $0 <caminho_arquivo.sql.gz.enc>" >&2
  exit 1
fi
if [ -z "${BACKUP_PASSPHRASE:-}" ]; then
  echo "Erro: defina BACKUP_PASSPHRASE no ambiente." >&2
  exit 1
fi

cleanup() {
  docker exec "$DB_CONTAINER" psql -U "$DB_ADMIN_USER" -d postgres \
    -c "DROP DATABASE IF EXISTS ${TEMP_DB};" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker exec "$DB_CONTAINER" psql -U "$DB_ADMIN_USER" -d postgres \
  -c "CREATE DATABASE ${TEMP_DB};" >/dev/null

python3 -c '
import hashlib, hmac, os, sys
raw = sys.stdin.buffer.read()
if len(raw) < 52 or raw[:4] != b"CRP1":
    raise SystemExit("Formato de backup invalido")
nonce, tag, ct = raw[4:20], raw[20:52], raw[52:]
key = hashlib.sha256(os.environ["BACKUP_PASSPHRASE"].encode("utf-8")).digest()
expected = hmac.new(key, nonce + ct, hashlib.sha256).digest()
if not hmac.compare_digest(tag, expected):
    raise SystemExit("Falha de integridade/senha do backup")
stream = bytearray()
counter = 0
while len(stream) < len(ct):
    stream.extend(hashlib.sha256(key + nonce + counter.to_bytes(4, "big")).digest())
    counter += 1
sys.stdout.buffer.write(bytes(a ^ b for a, b in zip(ct, stream)))
' < "$BACKUP_FILE" \
  | gunzip \
  | docker exec -i "$DB_CONTAINER" psql -v ON_ERROR_STOP=1 -U "$DB_ADMIN_USER" -d "$TEMP_DB" >/dev/null

TABLE_COUNT=$(docker exec "$DB_CONTAINER" psql -tAc \
  "SELECT count(*) FROM information_schema.tables WHERE table_schema='public';" \
  -U "$DB_ADMIN_USER" -d "$TEMP_DB")

echo "Restore test OK: ${TABLE_COUNT} tabelas restauradas em banco temporário (removido ao sair)."
