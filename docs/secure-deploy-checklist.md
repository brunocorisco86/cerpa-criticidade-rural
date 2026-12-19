# Checklist de Deploy Seguro (Fase 0)

Execute sempre antes de publicar ou após rotacionar credenciais:

1. **Variáveis obrigatórias no `.env` (`chmod 600`, fora do Git):**
   - `APP_ENV=production`
   - `EXPOSE_API_DOCS=false`
   - `DATABASE_URL=postgresql+asyncpg://...` (SQLite é bloqueado em produção)
   - `JWT_SECRET_KEY` aleatória com **≥ 32 caracteres** (sem placeholders)
   - `SETTINGS_ENCRYPTION_KEY` aleatória com **≥ 32 caracteres**
   - `CORS_ORIGINS` com origens HTTPS explícitas (sem `*`)
2. **Rotação pós-bootstrap:**
   - Após o primeiro login como `ADMIN_COOP`, **troque a senha** e **remova** `BOOTSTRAP_ADMIN_PASSWORD` do `.env`.
   - O `scripts/seed.py` ignora automaticamente `BOOTSTRAP_ADMIN_*` quando já existe qualquer `ADMIN_COOP` no banco.
3. **Verificação pós-deploy:**
   - `GET /cerpa/health` → `200`
   - `GET /cerpa/docs`, `/cerpa/redoc`, `/cerpa/openapi.json`, `/cerpa/metrics` → `404`
   - `GET /cerpa/api/v1/admin/settings` (sem token) → `401`
   - `docker stats --no-stream cerpa-api` → `<= 128 MiB`
4. **Rollback imediato:**
   ```bash
   cd /root/projetos/cerpa
   git checkout <commit_anterior> # ou restaurar backup
   docker compose up -d --build
   ```
