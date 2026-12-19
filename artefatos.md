## 1. `idea.md`

```markdown
# Painel de Criticidade Elétrica Rural (CERPA)

## 1. Problema
Durante quedas de energia na zona rural, a cooperativa de eletrificação (CERPA) recebe múltiplos chamados simultâneos sem visibilidade em tempo real da **criticidade biológica e estrutural** de cada propriedade. Um aviário Dark House com aves em fase final ou um tanque de piscicultura revestido com alta biomassa pode sofrer mortalidade em massa em poucos minutos sem energia, enquanto um galpão em vazio sanitário ou de cortina aberta suporta uma janela maior de atendimento.

## 2. Proposta de Valor
Fornecer um serviço web instalável (**PWA**) onde:
- **Produtores rurais** (via celular, mobile-first) mantêm cadastradas suas estruturas produtivas, data de alojamento e status de gerador, vinculando à sua **Unidade Consumidora (UC)** e **GPS**.
- **Operadores da CERPA** visualizam um painel em tempo real com um **Índice de Criticidade (0 a 100)** calculado dinamicamente, permitindo priorizar o despacho de equipes de plantão com base no risco real de perda animal.

## 3. Regras de Domínio e Matriz de Criticidade (v0.1)
A criticidade é calculada dinamicamente por estrutura ativa (unidades em **Vazio Sanitário** recebem pontuação `0`).

### 3.1. Peso Estrutural (Base)
- **Avicultura:**
  - Isopainel / Dark House / Climatizado Fechado: **Alto** (sem ventilação natural).
  - Cortina (manual/automática): **Médio/Baixo** (permite abertura em emergência).
- **Suinocultura:**
  - Galpão Fechado / Climatizado: **Alto**.
  - Cortina / Aberto: **Médio/Baixo**.
- **Piscicultura:**
  - Tanque Revestido (Geomembrana): **Alto** (alta densidade, dependência total de aeradores).
  - Tanque Escavado: **Médio** (maior inércia de oxigênio dissolvido).

### 3.2. Fator Dinâmico de Idade / Fase
Calculado automaticamente a partir da `data_alojamento` (evita atualização manual constante):
- **Avicultura:** Risco elevado nos extremos (0–7 dias: aquecimento; >28 dias: alta biomassa/calor metabólico).
- **Suinocultura:** Risco máximo em maternidade e terminação (alta densidade).
- **Piscicultura:** Risco cresce linearmente com os dias de cultivo / biomassa estimada (engorda e pré-abate).

### 3.3. Modificador de Contingência (Gerador)
- **Sem gerador:** Mantém 100% da criticidade (ou aplica bônus de urgência).
- **Gerador manual:** Redução moderada (requer deslocamento/acionamento humano).
- **Gerador automático (QTA):** Redução significativa de urgência imediata (mantém alerta de monitoramento).

## 4. Perfis de Acesso (RBAC)
| Role | Escopo | Permissões |
|---|---|---|
| `PRODUTOR` | Próprias UCs e estruturas | Criar/editar estruturas, informar alojamento/vazio sanitário, capturar GPS, atualizar status de gerador. |
| `OPERADOR_CERPA` | Global (Somente Leitura) | Visualizar ranking de criticidade, filtros (atividade, UC, gerador, região), mapa/GPS e telefone do produtor. |
| `ADMIN_COOP` | Global (Total) | Aprovar/inativar cadastros, gerenciar usuários/roles, ajustar pesos da matriz de criticidade e visualizar logs de auditoria. |

## 5. Escopo MVP vs. Futuro
### MVP (v0.1 - Hospedado em VPS)
- Cadastro e login simplificado por **CPF + senha**.
- PWA Mobile-First para o produtor cadastrar UC, GPS (via API do navegador), estruturas e data de alojamento.
- Painel Desktop/Tablet para a CERPA com ranking ordenado por criticidade e filtros rápidos.
- Campo `external_id` nas entidades principais para futura integração com ERPs (ex.: MTech/AgroCenter).

### Backlog (v0.2+)
- Sincronização automática de alojamentos via API/webhook externo (`external_id`).
- Integração com mapa de alimentadores/circuitos da CERPA (PostGIS).
- Botão "Estou sem energia" (alerta ativo do produtor) e notificações via Telegram/WhatsApp.

```

---

## 2. `BOOTSTRAP.md`

```markdown
# Premissas Técnicas e Arquitetura de Bootstrap

## 1. Stack Definida
- **Backend:** Python 3.12+ com **FastAPI**, SQLAlchemy 2.0 (async), Alembic (migrations), Pydantic v2.
- **Banco de Dados:** **PostgreSQL 16** (imagem Alpine ou padrão; preparado para extensão PostGIS no futuro).
- **Frontend:** **React 18 + Vite + TypeScript + Tailwind CSS**, configurado com `vite-plugin-pwa` (Service Worker, manifest, ícones e cache offline básico).
- **Autenticação:** JWT (Access + Refresh token) com login via **CPF** (somente dígitos, validado) + senha (hash Argon2/bcrypt).
- **Infraestrutura (VPS):** Docker + Docker Compose + **Caddy** (proxy reverso com HTTPS automático via Let's Encrypt — obrigatório para PWA e Geolocation API).

## 2. Estrutura de Pastas do Repositório
```text
.
├── AGENTS.md
├── BOOTSTRAP.md
├── idea.md
├── docker-compose.yml
├── Caddyfile
├── .env.example
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── alembic/
│   └── app/
│       ├── main.py
│       ├── core/          # config, security (JWT/CPF), rbac
│       ├── db/            # session, base
│       ├── models/        # SQLAlchemy models
│       ├── schemas/       # Pydantic schemas
│       ├── services/      # criticality_engine.py
│       └── api/v1/        # routers (auth, producers, units, dashboard, admin)
└── frontend/
    ├── Dockerfile
    ├── package.json
    ├── vite.config.ts     # configuração vite-plugin-pwa
    └── src/
        ├── api/           # client axios/fetch + interceptors JWT
        ├── auth/          # context e guardas de rota por RBAC
        ├── pages/
        │   ├── producer/  # fluxo mobile-first (cadastro UC/estruturas)
        │   ├── cerpa/     # painel de criticidade e filtros
        │   └── admin/     # gestão de usuários e pesos
        └── components/

```

## 3. Modelo de Dados Inicial (Resumo)

* **`users`**: `id`, `cpf` (unique, index), `full_name`, `phone`, `password_hash`, `role` (`PRODUTOR` | `OPERADOR_CERPA` | `ADMIN_COOP`), `is_active`, `external_id` (nullable, unique), `created_at`.
* **`consumer_units` (UCs)**: `id`, `user_id` (FK), `uc_code` (número da UC na CERPA, unique), `property_name`, `latitude`, `longitude`, `has_generator` (`NONE` | `MANUAL` | `AUTO`), `external_id` (nullable, index), `updated_at`.
* **`production_structures`**: `id`, `consumer_unit_id` (FK), `activity_type` (`AVICULTURA` | `SUINOCULTURA` | `PISCICULTURA`), `structure_type` (`ISOPAINEL` | `CORTINA` | `FECHADO` | `REVESTIDO` | `ESCAVADO`), `status` (`ATIVO` | `VAZIO_SANITARIO`), `housing_date` (date, nullable), `animal_count` (int, nullable), `external_id` (nullable, index), `updated_at`.
* **`criticality_weights`**: `id`, `activity_type`, `structure_type`, `base_weight`, `age_rules_json`, `updated_by`, `updated_at`.

## 4. Premissas de Deploy e Operação na VPS

1. **Baixo consumo de RAM:** Configurar Uvicorn com 1–2 workers no MVP; build estático do frontend servido diretamente pelo Caddy (evita rodar servidor Node em produção).
2. **HTTPS Obrigatório:** Sem TLS válido, o navegador bloqueia tanto a instalação do PWA quanto `navigator.geolocation.getCurrentPosition()`.
3. **Portabilidade:** Toda configuração sensível via `.env` (sem credenciais hardcoded) para facilitar a migração futura da VPS pessoal para o servidor da cooperativa.
4. **Idempotência:** Migrations via Alembic executadas de forma controlada; seed inicial cria o primeiro `ADMIN_COOP` e os pesos padrão da matriz de criticidade.

```

---

## 3. `AGENTS.md`

```markdown
# AGENTS.md - Diretrizes para Agentes de Código

Este arquivo define as regras de arquitetura, convenções e validação para qualquer agente de código trabalhando neste repositório.

## Contexto do Projeto
Aplicação PWA para priorização de atendimento elétrico rural (CERPA), composta por API **FastAPI** (Python), banco **PostgreSQL** e frontend **React + Vite + Tailwind** (PWA).

## Regras de Arquitetura e Domínio
1. **Motor de Criticidade Isolado:** Toda lógica de cálculo de pontuação (0–100) deve residir em `backend/app/services/criticality_engine.py` como funções puras e testáveis. Nunca espalhar cálculo de risco em rotas ou no frontend.
2. **RBAC Estrito no Backend:** Nunca confiar apenas em ocultação de UI no frontend. Toda rota deve validar o perfil via dependências FastAPI (`require_roles(["OPERADOR_CERPA", "ADMIN_COOP"])`). Produtores só podem ler/escrever registros vinculados ao seu próprio `user_id`.
3. **CPF Normalizado:** Armazenar e consultar `cpf` sempre contendo apenas os 11 dígitos numéricos (strip de pontuação na entrada).
4. **Pronto para Integração (`external_id`):** Manter o campo opcional `external_id: str | None` em `users`, `consumer_units` e `production_structures` em todos os modelos, migrations e schemas de admin/integração.
5. **Mobile-First para Produtor:** Telas em `frontend/src/pages/producer/` devem priorizar botões grandes, formulários curtos, captura de GPS em 1 toque e funcionamento fluido em telas pequenas (360px+).

## Convenções de Código
- **Backend:** Type hints obrigatórios, Pydantic v2, SQLAlchemy 2.0 style (`select()`). Formatação com `ruff`.
- **Frontend:** TypeScript estrito (evitar `any`), componentes funcionais, Tailwind CSS.
- **Idioma:** Código (nomes de variáveis, tabelas, rotas, commits) em **inglês**; labels de interface, mensagens de erro para o usuário e documentação de negócio em **Português do Brasil (pt-BR)**.

## Comandos de Validação (Rodar antes de concluir tarefas)
- **Backend lint & testes:**
  ```bash
  cd backend && ruff check . && pytest

```

* **Frontend typecheck & build PWA:**
```bash
cd frontend && npm run typecheck && npm run build

```


* **Containers:**
```bash
docker compose config

```



## O que NÃO fazer

* Não criar endpoints sem validação de RBAC.
* Não commitar arquivos `.env` ou segredos.
* Não rodar `vite dev` no `docker-compose.yml` de produção — o frontend deve ser compilado e servido como arquivos estáticos pelo Caddy.

```

<ElicitationsGroup message="Com os documentos de bootstrap prontos, qual o próximo passo?">
  <Elicitation label="Gerar o docker-compose.yml, Caddyfile e .env.example prontos para VPS" query="Gere os arquivos docker-compose.yml, Caddyfile e .env.example configurados para rodar o FastAPI, PostgreSQL e o build estático do React PWA na minha VPS com HTTPS automático."/>
  <Elicitation label="Implementar o motor de criticidade (criticality_engine.py) com testes unitários" query="Escreva a implementação inicial do backend/app/services/criticality_engine.py com as regras de avicultura, suinocultura, piscicultura e gerador, acompanhado de testes em pytest."/>
  <Elicitation label="Criar a migration inicial SQLAlchemy/Alembic com todas as tabelas" query="Gere os modelos SQLAlchemy 2.0 (users, consumer_units, production_structures, criticality_weights) com suporte a RBAC e campo external_id."/>
</ElicitationsGroup>

```
