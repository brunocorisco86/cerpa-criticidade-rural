# Matriz RBAC, Administração Fechada e Segurança

## 1. Perfis de Acesso (RBAC)

| Recurso / Ação | `PRODUTOR` | `OPERADOR_CERPA` | `ADMIN_COOP` |
|---|:---:|:---:|:---:|
| Autenticar / Refresh / Logout | Próprio | Próprio | Próprio |
| Ver/atualizar próprio perfil | Próprio | Próprio | Próprio |
| Listar/criar/editar **Unidades Consumidoras (UC)** | Apenas próprias | Leitura global | Total |
| Listar/criar/editar **Estruturas Produtivas** | Apenas próprias | Leitura global | Total |
| **Registrar queda de energia** ("Estou sem energia") | Apenas próprias UCs | Criar em nome de UC | Total |
| Ver **fila de quedas ativas** e **ranking de criticidade** | Apenas próprias quedas | Global | Global |
| Atualizar status de queda (`DISPATCHED` / `RESOLVED`) | Não | Sim | Sim |
| Gerenciar **usuários e roles** | Não | Não | Sim |
| Ajustar **pesos da matriz de criticidade** | Não | Não | Sim |
| Gerenciar **configurações do sistema** (`system_settings`) | Não | Não | Sim |
| Visualizar **logs de auditoria** | Não | Não | Sim |

## 2. Separação entre Bootstrap de Infraestrutura e Administração Fechada

Para garantir que nenhuma variável de ambiente ou regra operacional fique exposta ou hardcoded:

1. **Bootstrap mínimo de infraestrutura** (somente via `.env` fora do git / Docker secret):
   - `DATABASE_URL` (conexão ao PostgreSQL da VPS)
   - `JWT_SECRET_KEY` (mínimo 32 caracteres aleatórios)
   - `BOOTSTRAP_ADMIN_CPF` / `BOOTSTRAP_ADMIN_PASSWORD` (usados apenas uma vez pelo script `seed.py`)
   - `CORS_ORIGINS` (lista restrita de origens permitidas)
   - `EXPOSE_API_DOCS` (`false` por padrão em produção)

2. **Configurações operacionais e de negócio** (armazenadas no PostgreSQL em `system_settings` e `criticality_weights`, **fechadas por `ADMIN_COOP`**):
   - Nome da cooperativa exibido após login
   - Bônus de criticidade para queda ativa
   - SLA alvo de atendimento (minutos) por faixa crítica
   - Pesos base por atividade/estrutura e regras de idade/gerador
   - Habilitação de auto-registro de produtores

## 3. Garantias de Não Exposição

- **Rotas de documentação desabilitadas em produção:** `/docs`, `/redoc` e `/openapi.json` retornam `404` quando `EXPOSE_API_DOCS=false`.
- **Sem vazamento de ambiente:** Nenhum endpoint retorna `os.environ`, strings de conexão, chaves ou versões internas sensíveis.
- **Erros genéricos:** Handler global de exceções retorna mensagem genérica em pt-BR sem stack trace.
- **Senhas seguras:** Hash com `argon2` (`argon2-cffi`) ou fallback seguro, nunca armazenadas ou logadas em texto claro.
- **Auditoria sanitizada:** `audit_logs` remove automaticamente campos com nomes sensíveis (`password`, `token`, `secret`, `key`).
