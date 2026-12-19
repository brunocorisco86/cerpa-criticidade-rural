# Painel de Criticidade Elétrica Rural (CERPA)

## 1. Problema
Durante quedas de energia na zona rural, a cooperativa de eletrificação (CERPA) recebe múltiplos chamados simultâneos sem visibilidade em tempo real da **criticidade biológica e estrutural** de cada propriedade. Um aviário Dark House com aves em fase final ou um tanque de piscicultura revestido com alta biomassa pode sofrer mortalidade em massa em poucos minutos sem energia, enquanto um galpão em vazio sanitário ou de cortina aberta suporta uma janela maior de atendimento.

## 2. Proposta de Valor
Fornecer um serviço web instalável (**PWA**, mobile-first e pronto para empacotamento em app via Capacitor) onde:
- **Produtores rurais** (via celular) mantêm cadastradas suas estruturas produtivas, data de alojamento, status de gerador, vinculando à sua **Unidade Consumidora (UC)** e **GPS**, e acionam rapidamente o registro **"Estou sem energia"**.
- **Operadores da CERPA** visualizam um painel em tempo real com **quedas abertas** e um **Índice de Criticidade (0 a 100)** calculado dinamicamente, permitindo priorizar o despacho de equipes de plantão com base no risco real de perda animal.
- **Administradores da cooperativa** gerenciam usuários, perfis (RBAC), pesos da matriz de criticidade e parâmetros operacionais em ambiente fechado — sem variáveis hardcoded ou expostas.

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

### 3.4. Bônus de Queda Ativa e Escopo do Chamado
- **Regra de negócio:** o chamado de queda de energia (`outage_reports`) é sempre aberto para a **granja / propriedade (Unidade Consumidora — `uc_code`)**, e **não** para uma estrutura individual (aviário, açude, galpão). A criticidade da UC é o maior score entre suas estruturas ativas.
- Quando existe um registro de queda aberto (`OPEN` / `DISPATCHED`) para a UC, o painel destaca o registro no topo da fila e aplica bônus configurável pelo admin para priorização imediata.

## 4. Perfis de Acesso (RBAC)
| Role | Escopo | Permissões |
|---|---|---|
| `PRODUTOR` | Próprias UCs e estruturas | Criar/editar estruturas, informar alojamento/vazio sanitário, capturar GPS, atualizar status de gerador, registrar e acompanhar queda de energia na própria UC. |
| `OPERADOR_CERPA` | Global (Operacional) | Visualizar ranking de criticidade, quedas ativas, filtros (atividade, UC, gerador, região/alimentador), mapa/GPS, telefone do produtor e atualizar status do atendimento (`OPEN` -> `DISPATCHED` -> `RESOLVED`). |
| `ADMIN_COOP` | Global (Total) | Aprovar/inativar cadastros, gerenciar usuários/roles, ajustar pesos da matriz de criticidade, gerenciar configurações do sistema (fechadas por RBAC) e visualizar logs de auditoria. |

## 5. Escopo MVP vs. Futuro
### MVP (v0.1 - PoC em VPS, <= 128MB RAM)
- Login por **CPF + senha** (sem rotas de documentação pública).
- PWA Mobile-First para o produtor cadastrar UC, GPS (1 toque), estruturas, alojamento e **registrar queda de energia**.
- Painel Desktop/Tablet para a CERPA com ranking ordenado por criticidade, quedas ativas e filtros rápidos.
- Administração fechada por RBAC para pesos, parâmetros operacionais, usuários e auditoria.
- Campo `external_id` nas entidades principais para futura integração com ERPs (ex.: MTech/AgroCenter).
- Pipeline de anonimização para importação de dados históricos da cooperativa.

### Backlog (v0.2+)
Consulte [docs/roadmap.md](docs/roadmap.md).
