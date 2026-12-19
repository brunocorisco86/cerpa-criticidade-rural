# Premissas Técnicas e Arquitetura de Bootstrap

## 1. Stack Definida
- **Backend:** Python 3.12+ com **FastAPI**, SQLAlchemy 2.0 (async), Alembic (migrations), Pydantic v2, Argon2/bcrypt.
- **Banco de Dados:** **PostgreSQL 16** (compartilhado com a instância já existente na VPS do PoC; preparado para extensão PostGIS no futuro).
- **Frontend:** **React 18 + Vite + TypeScript + Tailwind CSS**, configurado com `vite-plugin-pwa` (Service Worker, manifest, ícones e cache offline básico).
- **Portabilidade Mobile:** Arquitetura desacoplada (SPA estática + API REST stateless) pronta para empacotamento nativo via **Capacitor** (Android/iOS) sem reescrever telas.
- **Autenticação:** JWT (Access + Refresh token) com login via **CPF** (somente dígitos, validado) + senha (hash forte Argon2/bcrypt).
- **Infraestrutura (VPS PoC):** Docker + Docker Compose com **limite estrito de 128MB RAM** no container da API, conectado ao **PostgreSQL** e **Caddy** já existentes na VPS (build estático do frontend servido pelo Caddy, 0MB de Node em produção).

## 2. Estrutura de Pastas do Repositório
```text
.
├── AGENTS.md
├── BOOTSTRAP.md
├── idea.md
├── README.md
├── docker-compose.yml        # API limitada a 128MB RAM + redes externas (postgres/caddy)
├── Caddyfile.snippet         # bloco pronto para incluir no Caddy da VPS
├── .env.example              # apenas placeholders, nunca commitar .env
├── docs/
│   ├── data-requirements.md  # lista de dados da cooperativa + anonimização LGPD
│   ├── rbac-and-security.md  # matriz RBAC e política de não exposição
│   └── roadmap.md            # roadmap e backlog v0.1 -> v1.0
├── backend/
│   ├── Dockerfile            # imagem slim multi-stage, baixo consumo
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── alembic/
│   ├── scripts/
│   │   ├── seed.py           # seed idempotente (admin inicial via env + pesos + settings)
│   │   └── anonymize_coop.py # utilitário CLI para anonimizar CSV da cooperativa
│   ├── tests/
│   └── app/
│       ├── main.py
│       ├── core/             # config, security (JWT/CPF/password), rbac, audit
│       ├── db/               # session, base
│       ├── models/           # SQLAlchemy 2.0 models
│       ├── schemas/          # Pydantic v2 schemas
│       ├── services/         # criticality_engine.py, outage_service.py, settings_service.py
│       └── api/v1/           # routers (auth, producers, units, outages, dashboard, admin)
└── frontend/
    ├── Dockerfile            # apenas estágio de build estático (nginx opcional / volume para Caddy)
    ├── package.json
    ├── vite.config.ts        # vite-plugin-pwa
    └── src/
        ├── api/              # client HTTP + interceptors JWT
        ├── auth/             # context e guardas de rota por RBAC
        ├── pages/
        │   ├── producer/     # fluxo mobile-first (UC/estruturas/botão queda)
        │   ├── cerpa/        # painel de criticidade e fila de quedas
        │   └── admin/        # usuários, pesos, parâmetros fechados e auditoria
        └── components/
```

## 3. Modelo de Dados Inicial
- **`users`**: `id`, `cpf` (unique, index), `full_name`, `phone`, `password_hash`, `role` (`PRODUTOR` | `OPERADOR_CERPA` | `ADMIN_COOP`), `is_active`, `external_id` (nullable, unique), `created_at`.
- **`consumer_units` (UCs)**: `id`, `user_id` (FK), `uc_code` (unique), `property_name`, `region_feeder` (nullable), `latitude`, `longitude`, `has_generator` (`NONE` | `MANUAL` | `AUTO`), `external_id` (nullable, index), `updated_at`.
- **`production_structures`**: `id`, `consumer_unit_id` (FK), `activity_type` (`AVICULTURA` | `SUINOCULTURA` | `PISCICULTURA`), `structure_type` (`ISOPAINEL` | `CORTINA` | `FECHADO` | `REVESTIDO` | `ESCAVADO`), `status` (`ATIVO` | `VAZIO_SANITARIO`), `housing_date` (date, nullable), `animal_count` (int, nullable), `external_id` (nullable, index), `updated_at`.
- **`outage_reports`**: `id`, `consumer_unit_id` (FK), `reported_by_user_id` (FK), `status` (`OPEN` | `DISPATCHED` | `RESOLVED` | `CANCELLED`), `severity_note` (nullable), `criticality_snapshot` (float), `reported_at`, `dispatched_at`, `resolved_at`, `resolved_by_user_id`.
- **`criticality_weights`**: `id`, `activity_type`, `structure_type`, `base_weight`, `age_rules_json`, `updated_by`, `updated_at`.
- **`system_settings`**: `key` (PK), `value_json`, `description`, `is_sensitive`, `updated_by`, `updated_at` — configurações operacionais fechadas por `ADMIN_COOP`.
- **`audit_logs`**: `id`, `actor_user_id`, `action`, `resource_type`, `resource_id`, `details_json` (sem senhas/tokens), `created_at`.

## 4. Premissas de Deploy e Operação na VPS (<= 128MB RAM)
1. **Orçamento de memória:** Container da API com `mem_limit: 128m`, `PYTHONOPTIMIZE=1`, `MALLOC_ARENA_MAX=2`, pool de conexões SQLAlchemy enxuto (`pool_size=2`, `max_overflow=2`) e **1 worker Uvicorn**.
2. **Sem duplicar infraestrutura:** Reaproveita o PostgreSQL e o Caddy já em execução na VPS via rede Docker externa. Frontend compilado como estático servido pelo Caddy.
3. **HTTPS Obrigatório:** Necessário para instalação do PWA e `navigator.geolocation.getCurrentPosition()`.
4. **Zero exposição:** `/docs`, `/redoc` e `/openapi.json` desabilitados por padrão em produção; nenhuma variável de ambiente retornada por API; parâmetros operacionais alteráveis apenas via painel Admin com RBAC.
5. **Idempotência:** Migrations via Alembic + script de seed idempotente (cria `ADMIN_COOP` inicial somente se configurado e ainda não existir).
