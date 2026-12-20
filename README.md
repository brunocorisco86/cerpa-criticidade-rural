# CERPA — Painel de Criticidade Elétrica Rural

Serviço web instalável (**PWA mobile-first**, pronto para portabilidade via Capacitor) para **registro de quedas de energia** e **priorização dinâmica de atendimento rural** com base na criticidade biológica e estrutural das propriedades.

## Destaques
- **PoC ultra-leve (<= 128MB RAM):** Backend FastAPI com 1 worker Uvicorn e pool enxuto reutilizando PostgreSQL e Caddy já existentes na VPS.
- **Segurança por padrão:** RBAC estrito (`PRODUTOR`, `OPERADOR_CERPA`, `ADMIN_COOP`), senhas com Argon2, JWT access/refresh, OpenAPI desabilitado em produção e zero exposição de variáveis de ambiente.
- **Administração fechada:** Pesos de criticidade, limiares de SLA e parâmetros operacionais armazenados no PostgreSQL e editáveis apenas por `ADMIN_COOP`.
- **LGPD & Anonimização:** Pipeline CLI para anonimizar planilhas da cooperativa antes da importação.
- **Documentação:**
  - [Visão do Produto (idea.md)](idea.md)
  - [Arquitetura e Bootstrap (BOOTSTRAP.md)](BOOTSTRAP.md)
  - [MER/DER Agnóstico (docs/mer-der.md)](docs/mer-der.md)
  - [Guia de Extração MTech & Agrocenter](docs/erp-extraction-guide.md)
  - [Requisitos de Dados e Anonimização](docs/data-requirements.md)
  - [Matriz RBAC e Segurança](docs/rbac-and-security.md)
  - [Runbook de Migração para Infra da Cooperativa](docs/migration-to-coop-infra.md)
  - [Roadmap e Backlog](docs/roadmap.md)

## Produção (PoC VPS Hostinger)
- **URL:** `https://brunoconter.tech/cerpa/` (proxy reverso `hermes-caddy`, banco isolado `cerpa_db` em `hermes-db`)
- **Consumo típico da API:** ~66–70 MiB / 128 MiB RAM (`mem_limit: 128m`)
- **Rotas bloqueadas externamente:** `/docs`, `/redoc`, `/openapi.json`, `/metrics` (404)

## Quickstart Local (Testes)

### Backend
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
ruff check .
APP_ENV=test pytest -q
```
> Valores aceitos para `APP_ENV`: `production`, `development` ou `test`. Em `production`, `DATABASE_URL` (PostgreSQL), `JWT_SECRET_KEY` (≥ 32 chars) e `CORS_ORIGINS` explícito são obrigatórios.

### Frontend (PWA em `/cerpa/`)
```bash
cd frontend
npm install
npm run typecheck
# Build oficial para publicação em /cerpa/ (inclui verify-pwa-subpath.mjs)
npm run build:subpath
```

## Deploy na VPS (PoC <= 128MB RAM)
1. Copie `.env.example` para `.env` (`chmod 600`) e preencha valores fortes (nunca commite `.env`).
2. Crie o banco `cerpa_db` e usuário `cerpa_user` no PostgreSQL existente (`hermes-db`).
3. Suba a API limitada a 128MB RAM:
   ```bash
   docker compose up -d --build
   ```
4. Rode migrations e seed em container descartável (evita compartilhar os 128MB com o Uvicorn):
   ```bash
   docker compose run --rm --no-deps api alembic upgrade head
   docker compose run --rm --no-deps api python -m scripts.seed
   ```
5. Gere o build estático para `/cerpa/` com `npm run build:subpath`, copie `frontend/dist/` para `/root/projetos/whisperzap/portal/cerpa` e inclua o bloco de `Caddyfile.snippet` no `Caddyfile` da VPS.
