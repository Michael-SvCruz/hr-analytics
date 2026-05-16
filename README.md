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
│       └── models/
│           ├── staging/    # camada Silver (views) + sources (Bronze)
│           └── marts/      # camada Gold (tables — dim/fct)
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

**Fase 1 — Stack analítica configurada.** Pronto pra começar a modelagem dimensional.

### Já entregue

- Base completa de funcionários: 644 funcionários, 10 departamentos, 3 níveis hierárquicos (507 ativos)
- Base completa de registros de ponto: 139k batidas + 5.2k ausências em 6 meses (2025-11-01 → 2026-04-30)
- 4 ritmos de jornada por departamento: `admin_8h`, `diurno_2t`, `rev_24x7`, `rev_12x36`
- Pilotos independentes de funcionários e ponto (Eng. Clínica)
- Dashboard HTML de análise piloto + análise da base completa
- Stack DuckDB + dbt configurada com arquitetura Medallion (Bronze/Silver/Gold)
- Sources (Bronze) declarados apontando para os CSVs via `external_location`

### Próximos passos

1. Criar staging models (Silver) — tipagem correta, padronização, primeiros tests
2. Criar marts dimensionais (Gold) — `dim_funcionario`, `dim_tempo`, `fct_ponto`, `fct_jornada_diaria`
3. Métricas analíticas — absenteísmo, horas extras, atrasos por padrão temporal
4. Pytest para os geradores Python
5. Conversão CSV → Parquet quando volume crescer

## Documentação

- [`CLAUDE.md`](CLAUDE.md) — contexto rápido (estrutura, convenções, comandos)
- [`docs/decisions.md`](docs/decisions.md) — log cronológico de decisões
- [`docs/aprendizado/`](docs/aprendizado/) — documentação didática (conceitos de DE explicados)
- [`docs/analises/`](docs/analises/) — dashboards HTML
