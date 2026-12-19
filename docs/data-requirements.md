# Requisitos de Dados da Cooperativa e Guia de Anonimização (PoC)

Para validar a PoC de priorização de quedas de energia sem expor dados pessoais (LGPD), organize os dados da cooperativa seguindo a lista abaixo.

## 1. Dados Obrigatórios (Mínimo Viável para a PoC)

| Entidade | Campo Sugerido | Tipo | Exemplo (fictício) | Para que serve |
|---|---|---|---|---|
| **Produtor** | `id_produtor_origem` | string | `EXT-P-1042` | Chave para anonimização e futuro `external_id` |
| **UC (Unidade Consumidora)** | `uc_code` | string | `UC-900123` | Identificador elétrico da unidade |
| **UC** | `region_feeder` | string | `ALIM-04-NORTE` | Agrupamento por alimentador/região |
| **UC** | `has_generator` | enum | `NONE` / `MANUAL` / `AUTO` | Redutor de criticidade imediata |
| **UC** | `latitude` / `longitude` | float | `-24.2812` / `-53.8415` | Mapa e roteamento (usar coordenada aproximada/arredondada na PoC) |
| **Estrutura** | `activity_type` | enum | `AVICULTURA` / `SUINOCULTURA` / `PISCICULTURA` | Regra base de risco biológico |
| **Estrutura** | `structure_type` | enum | `ISOPAINEL` / `CORTINA` / `FECHADO` / `REVESTIDO` / `ESCAVADO` | Inércia térmica/oxigênio |
| **Estrutura** | `status` | enum | `ATIVO` / `VAZIO_SANITARIO` | Estruturas em vazio sanitário recebem nota `0` |
| **Estrutura** | `housing_date` | date | `2026-11-20` | Cálculo automático da idade/fase crítica |

## 2. Dados Recomendados (Enriquecimento de Priorização)

| Campo Sugerido | Tipo | Descrição |
|---|---|---|
| `animal_count` | int | Número de aves/suínos/peixes ou biomassa estimada |
| `generator_autonomy_hours` | float | Autonomia estimada do gerador (combustível) |
| `circuit_phase` | enum | Monofásico / Bifásico / Trifásico |
| `historical_outages_90d` | int | Quantidade de quedas nos últimos 90 dias |
| `avg_restoration_minutes` | int | Tempo médio histórico de restabelecimento |
| `critical_equipment` | string | Ex.: `exaustores, nebulização, aeradores, aquecedor` |

## 3. Dados Que NÃO Devem Vir em Texto Aberto na PoC (Anonimizar / Remover)

- Nome completo do produtor → substituir por `Produtor #<hash-curto>`.
- CPF / CNPJ real → substituir por CPF sintético válido gerado de forma determinística via HMAC-SHA256 com salt secreto.
- Telefone / WhatsApp real → substituir por número fictício (`00000000000`) ou mascarado.
- Endereço postal completo / matrícula de imóvel → remover.
- Coordenadas GPS exatas da residência → arredondar para 3 casas decimais (~110m) na PoC se quiser privacidade espacial.
- Valores financeiros / faturas de energia → não são necessários.

## 4. Como Anonimizar Antes de Importar

Use o utilitário incluído neste repositório (`backend/scripts/anonymize_coop.py`):

```bash
# Defina um salt aleatório apenas na sua sessão (não salve no repo)
export ANON_SALT="coloque-uma-frase-aleatoria-aqui"

python3 backend/scripts/anonymize_coop.py \
  --input data/raw/base_cooperativa.csv \
  --output data/private/base_anonimizada.csv
```

O script:
1. Gera `cpf_anon` (11 dígitos sintéticos com DV válido) via HMAC-SHA256 truncado.
2. Substitui `full_name` por `Produtor Anônimo <id>`.
3. Mascara `phone` para `(00) 00000-0000`.
4. Substitui `uc_code` por `UC-<hash>` (se `--hash-uc` for passado).
5. Arredonda `latitude` e `longitude` para 3 casas decimais (evita expor sede exata).
6. Mantém intactos os campos zootécnicos (`activity_type`, `structure_type`, `status`, `housing_date`, `animal_count`, `has_generator`, `region_feeder`).

## 5. Checklist de Entrega do Arquivo
- Formato preferencial: **CSV UTF-8** (separado por `,` ou `;`).
- Sem linhas de subtotal ou células mescladas.
- Datas em formato `YYYY-MM-DD`.
- Confirmar que o arquivo real permanece em `data/raw/` (ignorado pelo `.gitignore`).
