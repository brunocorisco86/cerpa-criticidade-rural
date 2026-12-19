# MER / DER Agnóstico — Criticidade Elétrica Rural (CERPA)

Este documento apresenta o **Modelo Entidade-Relacionamento (MER/DER)** baseado nos dados reais inspecionados em `data/raw/` (**Agrocenter**, **MTech Dados Cadastrais** e **MTech Coordenadas** — sem expor nenhum dado pessoal/LGPD) e propõe uma arquitetura de banco **100% agnóstica quanto ao tipo de produtor rural**.

---

## 1. Diagnóstico das Fontes Reais (`data/raw/`)

| Fonte | Arquivo | Volume | Entidades presentes | Chaves naturais de origem |
|---|---|---:|---|---|
| **Agrocenter** | `administration-16_12_2026_15-30-16.xlsx` | 6 abas | `Consultores` (26), `Produtores` (382), `Fazendas` (438), `Aviários` (1.236), `Lotes` (5.934), `Geral` (438) | `Id produtor`, `Id da propriedade`, `Id do aviário`, `Lote` |
| **MTech (Cadastro)** | `export DADOS CADASTRAIS.xlsx` | 2.342 linhas × 60 cols | Propriedade + Aviário + Classificação + Cadeia logística + Técnico/Supervisor | `Matrícula`, `Código BP Associado`, `Código BP Propriedade`, `Número do Núcleo`, `Centro Custo` |
| **MTech (Geo)** | `aviarios.csv` | 2.309 linhas × 5 cols | Coordenadas de estruturas (`estrutura`, `nome produtor`, `latitude`, `longitude`, `tipo` vazio) | `estrutura` |

### Categorias reais encontradas no MTech (`export DADOS CADASTRAIS.xlsx`)
- **`Tipo Aviário Descrição`:** `Climatizado` (802), `Convencional` (286), `Isotermico` (72), vazio (1.181).
- **`Classificação Aviário`:** `2A` (455), `2D` (163), `1B` (147), `2B` (124), `1D` (62), `2C` (53), `1C` (45), `3B` (43), `1A` (30), `3A` (22), `1F` (2).
- **`Tipo de Produtor`:** `Parceria` (1.750), `Externo` (589).
- **`Tipo Fazenda`:** `Criação de Corte` (2.339).

> **Observação importante:** o `aviarios.csv` traz apenas coordenadas (coluna `tipo` vazia em todas as linhas). Logo, o cruzamento de **coordenadas (CSV)** com **classificação técnica (MTech XLSX)** e **lotes ativos (Agrocenter XLSX)** é essencial.

---

## 2. Como Deixar o Banco Agnóstico ao Tipo de Produtor Rural

Hoje o MVP usa `ENUM` fixo (`AVICULTURA`, `SUINOCULTURA`, `PISCICULTURA`) e colunas específicas (`animal_count`). Para suportar **qualquer atividade rural** (avicultura, suinocultura, piscicultura, **bovinocultura de leite, câmaras frias, irrigação, secagem de grãos, viveiros, estufas**) sem alterar tabelas nem redeployar código, aplicamos 5 padrões:

1. **Catálogo de Domínios Produtivos (`production_domains`)** em vez de `ENUM` fixo.
   - Ex.: `POULTRY`, `SWINE`, `AQUACULTURE`, `DAIRY`, `IRRIGATION`, `COLD_STORAGE`, `GRAIN_DRYING`.
2. **Catálogo de Tipos de Estrutura/Equipamento (`structure_types`)** vinculado a `production_domains`.
   - Ex. em Avicultura: `ISOTERMICO`, `CLIMATIZADO`, `CONVENCIONAL`.
   - Ex. em Leite: `TANQUE_RESFRIAMENTO`, `ORDENHA_ROBOTIZADA`.
   - Ex. em Piscicultura: `REVESTIDO`, `ESCAVADO`.
3. **Tabela de Identificadores Externos (`external_identifiers`)** — de-para multi-ERP.
   - Permite vincular a **mesma** propriedade/estrutura simultaneamente ao **MTech** (`Matrícula`/`BP`), **Agrocenter** (`Id`), **CERPA** (`UC`) e sistemas futuros sem adicionar colunas a cada integração.
4. **Ciclo Produtivo Genérico (`production_cycles`)** em vez de misturar data de alojamento dentro da estrutura.
   - Guarda histórico de lotes (`started_at`, `expected_end_at`, `ended_at`, `status`, `load_value`, `load_unit` — ex.: `32000` + `BIRDS`, `4500` + `LITERS`, `12` + `TONS_BIOMASS`).
   - Se não houver ciclo aberto, a estrutura está em **vazio sanitário / ociosa** (criticidade `0`).
5. **Atributos Extensíveis (`JSONB`) + Perfis de Criticidade (`criticality_profiles`)**.
   - Dados específicos (ex.: `classificacao_aviario`, `area_alojamento_m2`, `capacidade_racao`, `abatedouro`, `incubatorio`, `distancia_abatedouro_km`) ficam em `properties_json` / `metrics_json` (JSONB no PostgreSQL).
   - Pesos e curvas de risco por idade/carga ficam em `criticality_profiles`, permitindo cadastrar novas atividades apenas pela tela `ADMIN_COOP`.

---

## 3. Diagrama ER (DER Agnóstico — Mermaid)

```mermaid
erDiagram
    USERS ||--o{ PARTY_ROLES : "has"
    PRODUCERS ||--o{ PROPERTIES : "owns"
    ADVISORS ||--o{ PROPERTIES : "assists"
    PROPERTIES ||--o{ CONSUMER_UNITS : "powered_by"
    ELECTRICAL_ASSETS ||--o{ ELECTRICAL_ASSETS : "parent"
    ELECTRICAL_ASSETS ||--o{ CONSUMER_UNITS : "feeds"

    CONSUMER_UNITS ||--o{ PRODUCTION_ASSETS : "supplies"
    PRODUCTION_DOMAINS ||--o{ STRUCTURE_TYPES : "defines"
    STRUCTURE_TYPES ||--o{ PRODUCTION_ASSETS : "classifies"
    STRUCTURE_TYPES ||--o{ CRITICALITY_PROFILES : "scores"

    PRODUCTION_ASSETS ||--o{ PRODUCTION_CYCLES : "runs"
    PRODUCTION_ASSETS ||--o{ CONTINGENCY_RESOURCES : "protected_by"
    CONSUMER_UNITS ||--o{ CONTINGENCY_RESOURCES : "protected_by"

    CONSUMER_UNITS ||--o{ OUTAGE_REPORTS : "suffers"
    OUTAGE_REPORTS ||--o{ NOTIFICATION_DELIVERIES : "triggers"

    EXTERNAL_IDENTIFIERS }o--|| PRODUCERS : "maps"
    EXTERNAL_IDENTIFIERS }o--|| PROPERTIES : "maps"
    EXTERNAL_IDENTIFIERS }o--|| PRODUCTION_ASSETS : "maps"
    EXTERNAL_IDENTIFIERS }o--|| PRODUCTION_CYCLES : "maps"

    USERS {
        int id PK
        string cpf UK
        string full_name
        string phone
        string password_hash
        string role
        bool is_active
    }

    PRODUCERS {
        int id PK
        int user_id FK
        string display_name
        string producer_category "PARCERIA | EXTERNO | COOPERADO"
        string phone_masked
        bool is_active
    }

    ADVISORS {
        int id PK
        string full_name
        string role_type "CONSULTOR | TECNICO | SUPERVISOR"
        string email
    }

    PROPERTIES {
        int id PK
        int producer_id FK
        int advisor_id FK
        string name
        string state_code
        string city_name
        string district_name
        string nucleus_code "Numero do Nucleo"
        string cost_center
        jsonb metadata_json "global_gap, alo_free, abatedouro, fabrica_racao"
    }

    CONSUMER_UNITS {
        int id PK
        int property_id FK
        int feeder_asset_id FK
        string uc_code UK
        string region_feeder
        float latitude
        float longitude
        datetime updated_at
    }

    ELECTRICAL_ASSETS {
        int id PK
        int parent_asset_id FK
        string asset_type "FEEDER | RECLOSER | FUSE | TRANSFORMER"
        string code UK
        string name
        float latitude
        float longitude
    }

    PRODUCTION_DOMAINS {
        int id PK
        string code UK "POULTRY | SWINE | AQUACULTURE | DAIRY | IRRIGATION"
        string name
        string default_load_unit "BIRDS | HEADS | BIOMASS_KG | LITERS | HECTARES"
        bool is_active
    }

    STRUCTURE_TYPES {
        int id PK
        int domain_id FK
        string code UK "ISOTERMICO | CLIMATIZADO | CONVENCIONAL | REVESTIDO"
        string name
        string default_classification "ex: 2A, 2D, 1B"
        jsonb attribute_schema_json
    }

    PRODUCTION_ASSETS {
        int id PK
        int consumer_unit_id FK
        int structure_type_id FK
        string label "Aviario 1 | Tanque 4 | Pivô Sul"
        string status "ACTIVE | EMPTY | MAINTENANCE | INACTIVE"
        float capacity_value
        float area_m2
        float latitude
        float longitude
        jsonb attributes_json "classificacao_aviario, cap_racao, etc."
        bool is_active
    }

    PRODUCTION_CYCLES {
        int id PK
        int production_asset_id FK
        string cycle_code "Lote"
        date started_at "Data de Alojamento"
        date expected_end_at
        date ended_at
        float load_value "Quantidade Alojada"
        string load_unit "BIRDS | HEADS | LITERS | KG"
        string status "OPEN | CLOSED"
        jsonb metrics_json
    }

    CONTINGENCY_RESOURCES {
        int id PK
        int consumer_unit_id FK
        int production_asset_id FK
        string resource_type "GENERATOR_AUTO | GENERATOR_MANUAL | BATTERY | GRAVITY_VENT"
        float autonomy_hours
        string status "READY | MAINTENANCE | OFFLINE"
    }

    CRITICALITY_PROFILES {
        int id PK
        int structure_type_id FK
        float base_weight
        jsonb phase_curve_json "ex: avicultura extremos, piscicultura linear"
        jsonb contingency_multipliers_json
        float outage_bonus
    }

    EXTERNAL_IDENTIFIERS {
        int id PK
        string source_system "MTECH | AGROCENTER | CERPA | ERP"
        string entity_type "PRODUCER | PROPERTY | ASSET | CYCLE | ADVISOR"
        int entity_id
        string external_key "Matricula | BP | Id"
        datetime synced_at
    }

    OUTAGE_REPORTS {
        int id PK
        int consumer_unit_id FK
        int reported_by_user_id FK
        string client_event_id UK
        string status "OPEN | DISPATCHED | RESOLVED | CANCELLED"
        float criticality_snapshot
        datetime reported_at
        datetime producer_restored_at
        datetime resolved_at
        int duration_minutes
    }

    NOTIFICATION_DELIVERIES {
        int id PK
        int outage_report_id FK
        string channel "TELEGRAM | WHATSAPP | WEB_PUSH"
        string status "SENT | FAILED"
        datetime sent_at
    }
```

---

## 4. Mapeamento DE → PARA das Fontes Reais (`data/raw/`)

| Entidade Agnóstica | Agrocenter (`administration-*.xlsx`) | MTech Cadastro (`export DADOS CADASTRAIS.xlsx`) | MTech Geo (`aviarios.csv`) |
|---|---|---|---|
| `PRODUCERS` | Aba `Produtores`: `Id`, `Nome`, `CPF`, `Telefone`, `Celular` | `Código BP Associado`, `Matrícula`, `Nome do Integrado`, `Tipo de Produtor` (`Parceria`/`Externo`) | `nome produtor` (chave auxiliar de match) |
| `ADVISORS` | Aba `Consultores`: `ID`, `Nome`, `Email` | `Técnico Agropecuário` / `Nome Técnico`, `Supervisor Técnico` / `Nome Supervisor` | — |
| `PROPERTIES` | Aba `Fazendas`: `Id`, `Nome`, `Id do produtor responsável` | `Código BP Propriedade`, `Nome Estab Avícola`, `Número do Núcleo`, `Centro Custo`, `Cidade`, `Distrito`, `Estado`, `Abatedouro`, `Fábrica Ração Principal`, `Incubatório`, `Global Gap`, `ALO FREE` | — |
| `PRODUCTION_ASSETS` | Aba `Aviários`: `Id do aviário`, `Nome do aviário`, `Latitude`, `Longitude` | `Aviário`, `Tipo Aviário Descrição` (`Climatizado`/`Convencional`/`Isotermico`), `Classificação Aviário` (`2A`, `1B`...), `Área Alojamento`, `Cap Aloj`, `Capacidade Ração`, `Ativo`, `Latitude/Longitude Desinfecção` | `estrutura`, `latitude`, `longitude` |
| `PRODUCTION_CYCLES` | Aba `Lotes`: `ID`, `Lote`, `Quantidade Alojada`, `Data de Alojamento`, `Aviário` | — (sem lotes ativos nesse export cadastral) | — |
| `EXTERNAL_IDENTIFIERS` | `source_system = 'AGROCENTER'` | `source_system = 'MTECH'` (`Matrícula`, `BP Associado`, `BP Propriedade`) | `source_system = 'MTECH_GEO'` |

---

## 5. Como Evoluir Sem Quebrar o Que Já Está no Ar

O banco atual em produção (`cerpa_db`, migrations `0001`–`0004`) continua funcionando normalmente para a PoC. A evolução recomendada para o modelo agnóstico segue 3 passos incrementais:

1. **Fase A — Catálogo & De-para (aditivo, zero breaking change):**
   - Criar `production_domains`, `structure_types`, `external_identifiers` e `production_cycles`.
   - Popular automaticamente `POULTRY` com os 3 tipos reais do MTech (`ISOTERMICO`, `CLIMATIZADO`, `CONVENCIONAL`) e manter `SWINE`/`AQUACULTURE` cadastrados.
2. **Fase B — ETL de Carga dos 3 arquivos de `data/raw/` (anonimizados):**
   - Cruzar `MTech Cadastro` (classificação técnica) + `MTech Geo` (lat/lon) + `Agrocenter` (lotes ativos e `Data de Alojamento`).
   - Anonimizar PII antes de gravar no `cerpa_db` (`CPF`, nome, telefone, email, endereço).
3. **Fase C — Expansão Multi-Cadeia:**
   - Para incluir **Leite, Silagem, Irrigação ou Suinocultura**, basta inserir registros em `production_domains`, `structure_types` e `criticality_profiles` — **zero alteração de schema**.
