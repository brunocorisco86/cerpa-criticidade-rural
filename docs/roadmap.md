# Roadmap e Backlog — Painel de Criticidade Rural (CERPA)

## v0.1 — PoC Operacional em VPS (<= 128MB RAM) ✅ (Bootstrap atual)
- [x] Autenticação JWT (access + refresh) via CPF + senha com hash Argon2.
- [x] RBAC estrito no backend (`PRODUTOR`, `OPERADOR_CERPA`, `ADMIN_COOP`).
- [x] Cadastro de Unidades Consumidoras (UC), GPS (1 toque) e gerador.
- [x] Cadastro de estruturas produtivas (`AVICULTURA`, `SUINOCULTURA`, `PISCICULTURA`) e vazio sanitário.
- [x] Motor isolado de criticidade (0–100) com regras de estrutura, idade/fase, gerador e bônus de queda.
- [x] Registro de queda de energia ("Estou sem energia") e fila de despacho (`OPEN` → `DISPATCHED` → `RESOLVED`).
- [x] Painel administrativo fechado por RBAC (pesos, `system_settings`, usuários, auditoria).
- [x] PWA mobile-first (React + Vite + Tailwind + `vite-plugin-pwa`).
- [x] Utilitário CLI de anonimização LGPD para dados da cooperativa (`anonymize_coop.py`).
- [x] Container API enxuto com limite de 128MB RAM reutilizando PostgreSQL e Caddy da VPS.

## v0.2 — Operação em Campo & Alertas ✅
- [x] **Notificações ativas** (Telegram / webhook WhatsApp) quando houver queda em estrutura com criticidade >= limiar crítico (com credenciais cifradas em `system_settings`).
- [x] **Fila offline** no PWA para registrar queda de energia mesmo com sinal intermitente e reenviar automaticamente com idempotência (`client_event_id`).
- [x] **Check-in de restabelecimento** pelo produtor ("Energia voltou") com tempo real de interrupção (`duration_minutes`).
- [x] **Dashboard histórico** (MTTR médio/p90, regiões/alimentadores mais afetados, recorrência em 30/90 dias).
- [x] **Importador web seguro (ADMIN_COOP)** de CSV anonimizado com pré-visualização, bloqueio de PII e relatório de erros.

## v0.3 — Geoespacial & Alimentadores (Haversine / sem alterar `hermes-db`) ✅
- [x] Camada de **alimentadores, religadores, chaves fusíveis e transformadores** (`electrical_assets`) com aba **POIs Elétricos** em **Administração**.
- [x] Agrupamento automático de quedas por circuito/alimentador e proximidade **Haversine** ("provável abertura de religador/alimentador").
- [x] Correlação automática de cada cluster com o **POI elétrico mais próximo** (`nearest_asset_code`, `nearest_asset_distance_km`).
- [x] Mapa interativo **Leaflet** (lazy-loaded) com ícones por criticidade, ícones de POIs elétricos, foco ao clicar no card e modo **tela cheia** com filtros.
- [ ] (Opcional futuro) Ativar extensão **PostGIS** em banco dedicado caso haja escala de dezenas de milhares de ativos.

## v0.4 — Integrações ERP / Cooperativa (`external_id`) ✅
- [x] Sincronização automatizada de `housing_date`, `status` (vazio sanitário) e `animal_count` via `POST /api/v1/integrations/structures/sync` usando `external_id`.
- [x] API keys escopadas para integração machine-to-machine (`integration_api_keys`) com hash SHA-256, rotação, revogação e auditoria (`ADMIN_COOP`).
- [x] Relatórios gerenciais exportáveis em CSV (`GET /api/v1/reports/outages.csv?anonymize=true|false`) com anonimização LGPD opcional.

## v1.0 — App Nativo & Alta Disponibilidade ✅ (Pronto para publicação/cutover)
- [x] Configuração **Capacitor** ([capacitor.config.ts](../frontend/capacitor.config.ts)) pronta para empacotar o mesmo build PWA em Android/iOS.
- [x] Rate limiting leve no login ([rate_limit.py](../backend/app/core/rate_limit.py)) contra força bruta.
- [x] Métricas Prometheus internas (`GET /metrics` bloqueado externamente no Caddy).
- [x] Script de backup criptografado ([backup-postgres.sh](../infra/backup-postgres.sh)) e runbook de migração ([migration-to-coop-infra.md](migration-to-coop-infra.md)).
- [x] Guia de extração administrativa inicial MTech & Agrocenter ([erp-extraction-guide.md](erp-extraction-guide.md)).
- [ ] (Opcional futuro) Publicação nas lojas Android/iOS com biometria e push FCM/APNs nativo.

## v1.1 — Banco Agnóstico, MDM & Demonstração PoC ✅
- [x] MER/DER agnóstico a tipo de produtor rural ([mer-der.md](mer-der.md)) e migration aditiva `0005_v11_agnostic_catalog` (`production_domains`, `structure_type_catalog`, `production_cycles`, `external_identifiers`).
- [x] Seed multi-cadeia (`POULTRY`/`ISOTERMICO`/`CLIMATIZADO`/`CONVENCIONAL`, `SWINE`, `AQUACULTURE`, `DAIRY`, `IRRIGATION`).
- [x] ETL anonimizado (MTech Cadastro + MTech Coordenadas + Agrocenter) com geração sintética de UCs via **Faker (`pt_BR`)** e sanitização de coordenadas PR/MS (`etl_raw_to_anon.py`).
- [x] Seção **Cadastro & MDM** (`ADMIN_COOP`) com KPI de completude, busca e filtro de UCs sem GPS.
- [x] Script idempotente de ocorrências sintéticas no nível **UC/propriedade** (`seed_demo_poc.py`).
- [x] Diferenciação visual clara entre botão de ação (`⚡ Estou sem energia`) e estado informativo (`Chamado aberto — aguardando equipe CERPA`).

## Backlog Futuro (v1.2+)
- [ ] Vincular UCs explicitamente a POIs elétricos (`feeder_asset_id`) na aba **POIs Elétricos** / **MDM**.
- [ ] Refinar interface de edição in-line de GPS/gerador/produtor na aba **Cadastro & MDM**.
- [ ] Integrar webhook real do **Evolution API (WhatsApp)** já existente na VPS (`hermes-evolution-api`).
- [ ] Ativar Web Push nativo do PWA e sincronização automática com APIs do MTech/Agrocenter.
