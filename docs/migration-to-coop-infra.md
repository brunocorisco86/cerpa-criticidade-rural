# Runbook de Migração da VPS PoC para Infraestrutura da Cooperativa

## 1. Pré-requisitos no Servidor de Destino
- Docker + Docker Compose v2.
- PostgreSQL 16 (ou superior) dedicado com usuário próprio (`cerpa_user`) e database (`cerpa_db`).
- Proxy reverso com TLS válido (Caddy/Nginx/Traefik) — obrigatório para PWA e GPS.
- Chave de backup criptografado configurada via `infra/backup-postgres.sh`.

## 2. Checklist de Cutover
1. **Gerar segredos novos** (não reutilizar chaves da PoC):
   - `JWT_SECRET_KEY` (48+ bytes aleatórios)
   - `SETTINGS_ENCRYPTION_KEY` (32+ bytes aleatórios)
   - Senha forte do `cerpa_user` no PostgreSQL.
2. **Backup final da PoC:** executar `infra/backup-postgres.sh` na VPS Hostinger.
3. **Subir banco e restaurar dump:** restaurar no PostgreSQL dedicado da cooperativa.
4. **Subir `cerpa-api`:** ajustar `mem_limit` conforme volume (`256m–512m` para alta carga) e `CORS_ORIGINS` com o domínio oficial.
5. **Rodar migrations e validação:**
   ```bash
   docker compose run --rm --no-deps api alembic upgrade head
   ```
6. **Publicar frontend estático** (`vite build`) e validar:
   - `/health` → `200`
   - `/docs`, `/redoc`, `/openapi.json`, `/metrics` → bloqueados externamente (`404`).
   - Login, abertura de queda, ranking, clusters e exportação CSV anonimizada.
7. **Pós-cutover:** revogar chaves de integração temporárias da PoC em **Administração → API Keys ERP** e gerar novas para os ERPs em produção.
