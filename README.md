# hr-analytics

> Projeto de estudo em People Analytics — análise de dados sintéticos de funcionários de um hospital fictício em São Paulo - SP.

## Objetivo

Construir, do zero, um pipeline de análise de RH usando dados sintéticos. Projeto guiado pelo framework [AgentSpec](https://github.com/) para praticar Data Engineering com assistência de IA, **seguindo práticas de mercado** em cada decisão.

## Escopo

Bases sintéticas:

1. **Funcionários** — cadastro com hierarquia (admissão, cargo, salário, departamento, gestor)
2. **Registros de ponto** — batidas diárias por jornada (4 ritmos: admin, 24x7, 12x36, diurno 2t)
3. **Ausências** — faltas, atestados, férias

Mais bases e perguntas analíticas serão adicionadas ao longo do projeto.

## Stack

| Camada | Ferramenta | Por quê |
|---|---|---|
| Geração de dados | **Python + Faker** (`pt_BR`) | Dados sintéticos realistas com seed fixa (42) para reprodutibilidade |
| Armazenamento bruto | **CSV** (em `data/generated/`) | Git-diffable, human-readable, leitura direta pelo DuckDB |
| Engine analítica | **DuckDB** | OLAP embutida, SQL ANSI, zero infra |
| Transformações | **dbt** (`dbt-duckdb`) | Modelagem com refs, tests, lineage, docs — padrão da indústria |
| Visualização | **HTML + Chart.js** (CDN) | Dashboards auto-contidos para análises ad-hoc |

Decisão de stack documentada em [`docs/aprendizado/01-stack-duckdb-dbt.md`](docs/aprendizado/01-stack-duckdb-dbt.md).

## Estrutura

```text
hr-analytics/
├── data/
│   ├── raw/                # dados originais (se vierem de fontes externas)
│   └── generated/          # CSVs sintéticos gerados pelo Faker (regeneráveis, ignorados pelo git)
├── scripts/                # geração de dados em Python (Faker)
│   ├── gerar_funcionarios.py
│   ├── gerar_funcionarios_piloto.py
│   ├── gerar_registros_ponto.py
│   └── gerar_registros_ponto_piloto.py
├── analytics/              # stack analítica (DuckDB + dbt)
│   ├── hr.duckdb           # banco DuckDB (regenerável, ignorado pelo git)
│   └── hr_analytics/       # projeto dbt
│       ├── dbt_project.yml
│       ├── profiles.yml    # conexão (local, versionada no repo)
│       ├── packages.yml    # dbt_utils
│       ├── snapshots/      # SCD Type 2 (snap_funcionarios)
│       └── models/
│           ├── staging/    # camada Silver (views) + sources (Bronze)
│           └── marts/core/ # camada Gold (3 dims + 3 fatos)
├── notebooks/              # exploração futura
├── docs/
│   ├── decisions.md        # log cronológico de decisões
│   ├── analises/           # dashboards HTML
│   └── aprendizado/        # documentação didática (conceitos + tutoriais)
├── requirements.txt        # dependências Python pinadas
└── CLAUDE.md               # contexto rápido pro Claude
```

## Como rodar

### Setup inicial (uma vez)

```bash
# clone, crie venv, instale deps
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Gerar dados sintéticos

```bash
source .venv/bin/activate

# base completa de funcionários (644 funcionários, 10 departamentos)
python scripts/gerar_funcionarios.py

# base completa de registros de ponto (139k batidas, 6 meses)
python scripts/gerar_registros_ponto.py

# pilotos (independentes — geram suas próprias bases)
python scripts/gerar_funcionarios_piloto.py
python scripts/gerar_registros_ponto_piloto.py
```

### Rodar transformações dbt

```bash
source .venv/bin/activate
cd analytics/hr_analytics

dbt debug --profiles-dir .          # validar config
dbt run --profiles-dir .            # rodar todos os models
dbt test --profiles-dir .           # rodar tests
dbt docs generate --profiles-dir .  # gerar docs com lineage
dbt docs serve --profiles-dir .     # abrir docs em http://localhost:8080
```

## Status

**Fase 2 — Camada Gold dimensional concluída.** Pipeline Bronze → Silver → Gold operacional, com SCD Type 2 via snapshots. **124 tests passando** no `dbt build`.

### Já entregue

- **Dados sintéticos** — 644 funcionários (10 depto, 3 níveis, 507 ativos), 139k batidas + 5.2k ausências (2025-11 → 2026-04)
- **4 ritmos de jornada** por departamento: `admin_8h`, `diurno_2t`, `rev_24x7`, `rev_12x36`
- **Pilotos independentes** de funcionários e ponto (Eng. Clínica)
- **Camada Bronze** — 3 sources declarados via `external_location` (42 tests)
- **Camada Silver** — 3 staging views com tipagem + parsing de observação (30 tests)
- **Camada Gold** — star schema completo:
  - `dim_data` (calendário 2020-2027), `dim_departamento` (10 + grupo), `dim_funcionario` (**SCD2**)
  - `fct_ponto` (139k batidas), `fct_ausencia` (5.2k dias), `fct_jornada_diaria` (60k linhas funcionário/dia)
  - Surrogate keys via `dbt_utils.generate_surrogate_key`
  - Join temporal fato ↔ dim validado (0 NULLs em 144k linhas)
- **Snapshot SCD Type 2** (`snap_funcionarios`) com strategy `check`
- **Dashboards HTML** de análise piloto + base completa
- **Docs didáticos 01–07** — conceitos da stack, Medallion, Silver, Gold, snapshot/SCD2 (conceito + experimento)

### Próximos passos

1. Análises e dashboards sobre a Gold — absenteísmo por departamento, horas extras, atrasos por padrão temporal
2. Possível: semantic layer (dbt Semantic Layer ou Cube) pra padronizar métricas entre consumidores
3. Tests customizados em dbt e mais cobertura de qualidade de dados
4. Pytest para os geradores Python
5. Conversão CSV → Parquet quando volume crescer

## Documentação

- [`CLAUDE.md`](CLAUDE.md) — contexto rápido (estrutura, convenções, comandos)
- [`docs/decisions.md`](docs/decisions.md) — log cronológico de decisões
- [`docs/aprendizado/`](docs/aprendizado/) — documentação didática (conceitos de DE explicados)
- [`docs/analises/`](docs/analises/) — dashboards HTML
