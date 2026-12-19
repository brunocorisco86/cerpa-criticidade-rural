# AGENTS.md - Diretrizes para Agentes de Código

Este arquivo define as regras de arquitetura, convenções e validação para qualquer agente de código trabalhando neste repositório.

## Contexto do Projeto
Aplicação PWA para registro de quedas de energia e priorização de atendimento elétrico rural (CERPA), composta por API **FastAPI** (Python, <= 128MB RAM na VPS), banco **PostgreSQL** existente e frontend **React + Vite + Tailwind** (PWA mobile-first).

## Regras de Arquitetura, Segurança e Domínio
1. **Motor de Criticidade Isolado:** Toda lógica de cálculo de pontuação (0–100) deve residir em `backend/app/services/criticality_engine.py` como funções puras e testáveis. Nunca espalhar cálculo de risco em rotas ou no frontend.
2. **RBAC Estrito no Backend:** Nunca confiar apenas em ocultação de UI no frontend. Toda rota deve validar o perfil via dependências FastAPI (`require_roles([...])`). Produtores só podem ler/escrever registros vinculados ao seu próprio `user_id`.
3. **Não Expor Segredos, Rotas ou Ambiente:**
   - Desabilitar `/docs`, `/redoc` e `/openapi.json` quando `EXPOSE_API_DOCS=false` (padrão).
   - Nunca retornar variáveis de ambiente, chaves, senhas ou stack traces em respostas HTTP ou logs.
   - Parâmetros operacionais (pesos, bônus de queda, limiares de SLA, flags) ficam no banco (`system_settings` / `criticality_weights`) protegidos por `ADMIN_COOP` — não hardcodar nem expor em variáveis públicas do frontend.
4. **CPF Normalizado:** Armazenar e consultar `cpf` sempre contendo apenas os 11 dígitos numéricos (strip de pontuação e validação de dígitos verificadores na entrada).
5. **Anonimização LGPD:** Dados importados da cooperativa para PoC devem passar pelo pipeline `backend/scripts/anonymize_coop.py` antes de entrar no banco ou em testes.
6. **Pronto para Integração (`external_id`):** Manter o campo opcional `external_id: str | None` em `users`, `consumer_units` e `production_structures`.
7. **Mobile-First para Produtor:** Telas em `frontend/src/pages/producer/` devem priorizar botões grandes, formulários curtos, captura de GPS em 1 toque, botão de queda de energia acessível e funcionamento fluido em telas pequenas (360px+).

## Convenções de Código
- **Backend:** Type hints obrigatórios, Pydantic v2, SQLAlchemy 2.0 style (`select()`). Formatação com `ruff`.
- **Frontend:** TypeScript estrito (evitar `any`), componentes funcionais, Tailwind CSS.
- **Idioma:** Código (nomes de variáveis, tabelas, rotas, commits) em **inglês**; labels de interface, mensagens de erro para o usuário e documentação de negócio em **Português do Brasil (pt-BR)**.

## Comandos de Validação (Rodar antes de concluir tarefas)
- **Backend lint & testes:**
  ```bash
  cd backend && ruff check . && pytest
  ```
- **Frontend typecheck & build PWA:**
  ```bash
  cd frontend && npm run typecheck && npm run build
  ```
- **Containers:**
  ```bash
  docker compose config
  ```

## O que NÃO fazer
- Não criar endpoints sem validação de RBAC.
- Não commitar arquivos `.env`, dumps de dados reais da cooperativa ou segredos.
- Não rodar `vite dev` no `docker-compose.yml` de produção — o frontend deve ser compilado e servido como arquivos estáticos pelo Caddy.
- Não aumentar workers/pool de conexões além do orçamento de 128MB RAM na PoC sem validação.
