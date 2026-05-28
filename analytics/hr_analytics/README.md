# hr_analytics — projeto dbt

> Camada analítica do projeto **hr-analytics**. Transformações SQL via dbt sobre DuckDB, organizadas no padrão Medallion.

## Stack

- **dbt-core** `1.11.9` (adapter `dbt-duckdb` `1.10.1`)
- **DuckDB** `1.5.2` (banco em `../hr.duckdb`)

## Estrutura

```
hr_analytics/
├── dbt_project.yml          # config do projeto (materialização por camada)
├── profiles.yml             # conexão (local, versionada no repo)
├── packages.yml             # dependências (dbt_utils)
├── models/
│   ├── staging/             # Silver: views (limpeza, tipagem, parsing)
│   │   ├── sources.yml      # Bronze: declaração dos CSVs como sources
│   │   ├── schema.yml       # docs + tests dos staging models
│   │   ├── stg_funcionarios.sql
│   │   ├── stg_ponto.sql
│   │   └── stg_ausencias.sql
│   └── marts/core/          # Gold: tables (3 dims + 3 fatos)
│       ├── dim_data.sql               # calendário 2020-2027
│       ├── dim_departamento.sql       # 10 deptos + grupo
│       ├── dim_funcionario.sql        # SCD2 (lê do snapshot)
│       ├── fct_ponto.sql              # 1 linha por batida
│       ├── fct_ausencia.sql           # 1 linha por dia ausente
│       ├── fct_jornada_diaria.sql     # 1 linha por funcionário/dia
│       └── schema.yml                 # docs + tests dos marts
├── snapshots/
│   └── snap_funcionarios.sql # SCD type 2 (strategy=check)
├── analyses/                # SQL exploratório (não compilado)
├── macros/                  # macros Jinja reutilizáveis
├── seeds/                   # CSVs versionados (não usado aqui)
└── tests/                   # custom data tests (futuro)
```

## Comandos essenciais

> Todos exigem `--profiles-dir .` porque mantemos o `profiles.yml` local ao projeto (não em `~/.dbt/`).

### Setup

```bash
# do root do repo
source .venv/bin/activate
cd analytics/hr_analytics
```

### Validar conexão

```bash
dbt debug --profiles-dir .
```

### Build (run + test em sequência)

```bash
# tudo
dbt build --profiles-dir .

# só staging
dbt build --profiles-dir . --select staging

# um model específico
dbt build --profiles-dir . --select stg_funcionarios
```

### Run vs Test isolados

```bash
dbt run --profiles-dir .                     # materializa models, sem rodar tests
dbt test --profiles-dir .                    # roda só tests (models já materializados)
dbt test --profiles-dir . --select stg_ponto # tests de um model só
```

### Explorar dados

```bash
# preview de um model
dbt show --profiles-dir . --limit 5 --inline "SELECT * FROM {{ ref('stg_funcionarios') }}"

# query ad-hoc
dbt show --profiles-dir . --limit 10 --inline "
  SELECT departamento, COUNT(*) AS n
  FROM {{ ref('stg_funcionarios') }}
  WHERE situacao = 'ativo'
  GROUP BY 1 ORDER BY n DESC
"

# acesso direto via DuckDB CLI (se instalado)
duckdb ../hr.duckdb "SHOW ALL TABLES"
duckdb ../hr.duckdb "SELECT * FROM main_silver.stg_funcionarios LIMIT 5"
```

### Documentação gerada

```bash
dbt docs generate --profiles-dir .
dbt docs serve --profiles-dir .              # abre em http://localhost:8080
```

Mostra:
- Schema de cada model (colunas, tipos, descrições)
- **Lineage graph** — gráfico de dependências entre sources/models
- Tests aplicados a cada coluna
- SQL compilado vs SQL fonte

### Limpeza

```bash
dbt clean --profiles-dir .   # remove target/ e dbt_packages/
```

## Camadas (Medallion)

| Camada | Pasta | Materialização | Schema no DuckDB |
|---|---|---|---|
| Bronze | `sources.yml` (não persistido) | external (CSV lido on-the-fly) | — |
| Silver | `models/staging/` | view | `main_silver` |
| Gold | `models/marts/core/` | table | `main_gold` |
| SCD2 | `snapshots/` | table incremental (dbt) | `snapshots` |

## Snapshot

`snap_funcionarios` versiona o cadastro de funcionários quando mudam: cargo, nível, departamento, salário, situação ou data de desligamento. Estratégia `check` (sem `updated_at` na fonte).

```bash
dbt snapshot --profiles-dir .   # captura mudanças desde a última execução
```

Detalhes conceituais: [../../docs/aprendizado/06-snapshot-scd2-conceito.md](../../docs/aprendizado/06-snapshot-scd2-conceito.md). Lab reproduzível: [07-snapshot-scd2-experimento.md](../../docs/aprendizado/07-snapshot-scd2-experimento.md).

## Tests aplicados

Atualmente **124 tests** rodando, todos passando:

- **Bronze (sources)** — 42 tests: not_null/unique nas PKs, relationships entre fontes, accepted_values em enums estáveis
- **Silver (staging)** — 30 tests: not_null, unique, accepted_values (departamento/nível/situação/ritmo/tipo_batida/turno/tipo_ausência), relationships
- **Gold (marts)** — 42 tests: surrogate keys com not_null+unique, relationships fato → dim, accepted_values (grupo_departamento, status_dia), accepted_range (mês 1-12, horas 0-24), unique_combination_of_columns para garantir grão do agregado

## Documentação relacionada

- Conceitos: [../../docs/aprendizado/](../../docs/aprendizado/)
- Decisões do projeto: [../../docs/decisions.md](../../docs/decisions.md)
- Contexto rápido: [../../CLAUDE.md](../../CLAUDE.md)
