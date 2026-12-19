# Graph Report - 17 - CerpaCriticidadeRural  (2026-12-19)

## Corpus Check
- Corpus is ~16,001 words - fits in a single context window. You may not need a graph.

## Summary
- 318 nodes · 907 edges · 23 communities (10 shown, 1 thin omitted)
- Extraction: 82% EXTRACTED · 18% INFERRED · 0% AMBIGUOUS · INFERRED: 166 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Community 0
- Community 1
- Community 2
- Community 3
- Community 4
- Community 5
- Community 6
- Community 7
- Community 8
- Community 9
- Community 21

## God Nodes (most connected - your core abstractions)
1. `User` - 33 edges
2. `UserRole` - 30 edges
3. `calculate_structure_criticality()` - 28 edges
4. `ActivityType` - 21 edges
5. `get_criticality_ranking()` - 20 edges
6. `record_audit()` - 20 edges
7. `GeneratorType` - 19 edges
8. `StructureType` - 18 edges
9. `load_weights_map()` - 18 edges
10. `report_outage()` - 17 edges

## Surprising Connections (you probably didn't know these)
- `list_weights()` --uses--> `WeightOut`  [INFERRED]
  backend/app/api/v1/admin.py → backend/app/schemas/api.py
- `update_weight()` --uses--> `WeightOut`  [INFERRED]
  backend/app/api/v1/admin.py → backend/app/schemas/api.py
- `update_weight()` --uses--> `WeightUpdate`  [INFERRED]
  backend/app/api/v1/admin.py → backend/app/schemas/api.py
- `upsert_setting()` --uses--> `SystemSettingUpdate`  [INFERRED]
  backend/app/api/v1/admin.py → backend/app/schemas/api.py
- `list_audit_logs()` --uses--> `AuditLogOut`  [INFERRED]
  backend/app/api/v1/admin.py → backend/app/schemas/api.py

## Import Cycles
- None detected.

## Communities (23 total, 1 thin omitted)

### Community 0 - "Community 0"
Cohesion: 0.09
Nodes (36): ApiError, apiRequest(), loadStoredSession(), refreshSession(), saveStoredSession(), App(), AppShell(), View (+28 more)

### Community 1 - "Community 1"
Cohesion: 0.09
Nodes (33): get_me(), login(), AsyncSession, get, post, refresh(), get_settings(), Minimal infrastructure bootstrap settings. Business/operational parameters live… (+25 more)

### Community 2 - "Community 2"
Cohesion: 0.13
Nodes (38): AsyncClient, create_user(), list_audit_logs(), list_settings(), list_users(), list_weights(), AsyncSession, get (+30 more)

### Community 3 - "Community 3"
Cohesion: 0.06
Nodes (33): autoprefixer, dependencies, react, react-dom, devDependencies, autoprefixer, postcss, tailwindcss (+25 more)

### Community 4 - "Community 4"
Cohesion: 0.21
Nodes (25): ActivityType, GeneratorType, StructureStatus, StructureType, _utcnow(), calculate_age_days(), calculate_structure_criticality(), calculate_unit_max_criticality() (+17 more)

### Community 5 - "Community 5"
Cohesion: 0.17
Nodes (29): get_criticality_ranking(), ActivityType, AsyncSession, GeneratorType, get, _build_unit_out(), _can_access_unit(), create_structure() (+21 more)

### Community 6 - "Community 6"
Cohesion: 0.17
Nodes (27): list_outages(), AsyncSession, ConsumerUnit, get, patch, post, report_outage(), _to_outage_out() (+19 more)

### Community 7 - "Community 7"
Cohesion: 0.09
Nodes (21): compilerOptions, allowImportingTsExtensions, isolatedModules, jsx, lib, module, moduleDetection, moduleResolution (+13 more)

### Community 8 - "Community 8"
Cohesion: 0.20
Nodes (14): Any, sanitize_details(), anonymize_csv(), anonymize_row(), _hmac_token(), main(), CLI utility to anonymize cooperative CSV data before PoC import (LGPD). Usage:…, Generate a deterministic, synthetically valid 11-digit CPF from a seed value. (+6 more)

### Community 9 - "Community 9"
Cohesion: 0.48
Nodes (6): do_run_migrations(), get_url(), run_async_migrations(), run_migrations_offline(), run_migrations_online(), Connection

## Knowledge Gaps
- **46 isolated node(s):** `cerpa-criticidade-backend`, `name`, `private`, `version`, `type` (+41 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 105 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **1 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `Community 2` to `Community 1`, `Community 4`, `Community 5`, `Community 6`?**
  _High betweenness centrality (0.047) - this node is a cross-community bridge._
- **Why does `calculate_structure_criticality()` connect `Community 4` to `Community 5`, `Community 6`?**
  _High betweenness centrality (0.035) - this node is a cross-community bridge._
- **Why does `UserRole` connect `Community 2` to `Community 1`, `Community 4`, `Community 5`, `Community 6`?**
  _High betweenness centrality (0.029) - this node is a cross-community bridge._
- **Are the 20 inferred relationships involving `User` (e.g. with `list_users()` and `update_user()`) actually correct?**
  _`User` has 20 INFERRED edges - model-reasoned connections that need verification._
- **Are the 20 inferred relationships involving `UserRole` (e.g. with `create_user()` and `update_user()`) actually correct?**
  _`UserRole` has 20 INFERRED edges - model-reasoned connections that need verification._
- **Are the 4 inferred relationships involving `calculate_structure_criticality()` (e.g. with `ActivityType` and `GeneratorType`) actually correct?**
  _`calculate_structure_criticality()` has 4 INFERRED edges - model-reasoned connections that need verification._
- **Are the 13 inferred relationships involving `ActivityType` (e.g. with `get_criticality_ranking()` and `StructureCreate`) actually correct?**
  _`ActivityType` has 13 INFERRED edges - model-reasoned connections that need verification._