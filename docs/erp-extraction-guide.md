# Guia de Extração Inicial: MTech (Avicultura) & Agrocenter

Sim — **começar com extrações administrativas (CSV)** antes de integrar diretamente com APIs dos ERPs é a abordagem mais segura e rápida para validar a matriz de criticidade com dados reais anonimizados.

## Fluxo Recomendado (Sem Integrar Direto no ERP)

```text
MTech / Agrocenter (Export CSV)
        │
        ▼
  data/raw/  (fora do Git / .gitignore)
        │
        ▼
  backend/scripts/anonymize_coop.py  (anonimização LGPD + normalização de colunas)
        │
        ▼
  Painel Admin → Aba "Importar CSV" (Pré-visualizar → Confirmar)
```

---

## 1. Colunas Recomendadas na Extração — MTech (Fomento Avicultura)

| Campo no MTech (exemplo) | Campo Destino CERPA | Obrigatório | Observação |
|---|---|:---:|---|
| `COD_INTEGRADO` / `ID_PRODUTOR` | `external_id` | Sim | Usado para anonimização e futuro sync automático |
| `COD_AVIARIO` / `ID_GALPAO` | `structure_external_id` | Sim | Evita duplicar aviário ao reimportar |
| `NUM_UC` / `UC_CERPA` | `uc_code` | Sim | Chave da Unidade Consumidora |
| `ALIMENTADOR` / `REGIAO` | `region_feeder` | Não | Agrupamento de quedas (v0.3) |
| `TIPO_AVIARIO` / `ESTRUTURA` | `structure_type` | Sim | Mapear para `ISOPAINEL`, `FECHADO` ou `CORTINA` |
| `STATUS_LOTE` | `status` | Sim | `ATIVO` (com lote alojado) ou `VAZIO_SANITARIO` |
| `DATA_ALOJAMENTO` | `housing_date` | Sim (se ativo) | Formato `YYYY-MM-DD` (ou converter antes) |
| `QTDE_AVES` | `animal_count` | Não | Usado na estimativa de animais em risco |
| `GERADOR` | `has_generator` | Não | `NONE`, `MANUAL` ou `AUTO` |
| `LATITUDE` / `LONGITUDE` | `latitude` / `longitude` | Não | Arredondado para 3 casas na anonimização |

## 2. Colunas Recomendadas na Extração — Agrocenter

| Campo na Agrocenter (exemplo) | Campo Destino CERPA | Obrigatório | Observação |
|---|---|:---:|---|
| `id_produtor` / `matricula` | `external_id` | Sim | Identificador de origem |
| `id_aviario` / `id_tanque` / `lote_id` | `structure_external_id` | Sim | Chave para upsert idempotente |
| `uc_code` | `uc_code` | Sim | Mesmo padrão entre MTech e Agrocenter |
| `atividade` | `activity_type` | Sim | `AVICULTURA`, `SUINOCULTURA` ou `PISCICULTURA` |
| `tipo_estrutura` | `structure_type` | Sim | `ISOPAINEL`, `FECHADO`, `CORTINA`, `REVESTIDO`, `ESCAVADO` |
| `status` | `status` | Sim | `ATIVO` ou `VAZIO_SANITARIO` |
| `data_alojamento` | `housing_date` | Sim (se ativo) | `YYYY-MM-DD` |
| `populacao` / `qtd_animais` | `animal_count` | Não | Inteiro |
| `gerador` | `has_generator` | Não | `NONE`, `MANUAL`, `AUTO` |

---

## 3. Como Executar a Anonimização e Importar

```bash
# 1. Defina um salt aleatório apenas na sessão
export ANON_SALT="defina-uma-frase-secreta-local"

# 2. Extraia e anonimize o CSV do MTech (avicultura)
python3 -m backend.scripts.anonymize_coop \
  --input data/raw/mtech_avicultura.csv \
  --output data/private/mtech_anon.csv \
  --default-activity AVICULTURA

# 3. (Opcional) Extraia e anonimize o CSV da Agrocenter
python3 -m backend.scripts.anonymize_coop \
  --input data/raw/agrocenter_export.csv \
  --output data/private/agrocenter_anon.csv
```

4. Acesse `https://brunoconter.tech/cerpa/` como **`ADMIN_COOP`**.
5. Vá em **Administração → Importar CSV**.
6. Selecione o arquivo anonimizado (`mtech_anon.csv` ou `agrocenter_anon.csv`).
7. Clique em **Pré-visualizar** (o backend confirma zero PII e valida enums/datas).
8. Clique em **Confirmar Importação**.

> **Reimportação segura:** sempre que o MTech ou a Agrocenter gerar uma nova extração (ex.: uma vez por dia ou semana), o upsert por `uc_code` e `structure_external_id` atualiza `housing_date`, `status` e `animal_count` sem duplicar propriedades ou estruturas.
