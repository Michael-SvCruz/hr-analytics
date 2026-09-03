# hr-analytics

> Projeto de estudo em People Analytics — análise de dados sintéticos de funcionários de um hospital fictício em São Paulo - SP.

## Contexto rápido para o Claude

Este é um projeto de **aprendizado** do usuário Michael em Data Engineering, usando o framework AgentSpec (`~/repos/agentspec/`) como instrutor. Michael usa o projeto pra **praticar padrões de mercado**, não como toy project — defaults pra práticas profissionais reais, não atalhos pedagógicos.

## Objetivo

Construir, do zero, um pipeline de análise de RH usando dados sintéticos. **Fase 3 em andamento**: análises e dashboards interativos sobre a Gold (marts de relatório + dashboards HTML gerados). Fases 0–2 completas (geração, Bronze/Silver, Gold dimensional com SCD2).

## Stack

| Camada | Ferramenta | Versão |
|---|---|---|
| Geração de dados | Python 3.13 + Faker (`pt_BR`) | faker `40.15.0` |
| Armazenamento bruto | CSV em `data/generated/` | — |
| Engine analítica | DuckDB (banco em `analytics/hr.duckdb`) | `1.5.2` |
| Transformações | dbt-duckdb (projeto em `analytics/hr_analytics/`) | dbt-core `1.11.9`, dbt-duckdb `1.10.1` |
| Inspeção CSV interativa | csvkit via pipx (CLI isolada) | `2.2.0` |
| Visualização ad-hoc | HTML + Chart.js (CDN) | — |

Dependências Python pinadas em `requirements.txt`.

## Estrutura

```text
hr-analytics/
├── data/
│   ├── raw/                                  # dados externos (se houver)
│   └── generated/                            # CSVs (regeneráveis, ignorados pelo git)
│       ├── funcionarios.csv                  # base completa (644)
│       ├── funcionarios_eng_clinica.csv      # piloto (24)
│       ├── registros_ponto.csv               # base completa de ponto (139k batidas)
│       ├── registros_ponto_eng_clinica.csv   # piloto ponto (5.5k batidas)
│       ├── ausencias.csv                     # base completa (5.2k)
│       └── ausencias_eng_clinica.csv         # piloto (244)
├── scripts/                                  # geradores Python (Faker → CSV)
│   ├── gerar_funcionarios_piloto.py
│   ├── gerar_funcionarios.py
│   ├── gerar_registros_ponto_piloto.py
│   └── gerar_registros_ponto.py
├── analytics/                                # stack analítica (DuckDB + dbt)
│   ├── hr.duckdb                             # banco DuckDB (regenerável, ignorado pelo git)
│   └── hr_analytics/                         # projeto dbt
│       ├── dbt_project.yml                   # Medallion: staging→silver/views, marts→gold/tables
│       ├── profiles.yml                      # conexão local (versionada)
│       ├── packages.yml                      # dbt_utils
│       ├── snapshots/
│       │   └── snap_funcionarios.sql         # SCD Type 2 do cadastro
│       └── models/
│           ├── staging/                      # Silver (3 views) + Bronze sources
│           │   ├── sources.yml               # 3 sources com colunas completas + 42 tests
│           │   ├── schema.yml                # docs + 30 tests dos staging
│           │   ├── stg_funcionarios.sql
│           │   ├── stg_ponto.sql
│           │   └── stg_ausencias.sql
│           └── marts/
│               ├── core/                     # Gold core (3 dims + 3 fatos)
│               │   ├── dim_data.sql          # calendário 2020-2027
│               │   ├── dim_departamento.sql  # 10 deptos + grupo
│               │   ├── dim_funcionario.sql   # SCD2 (lê do snapshot)
│               │   ├── fct_ponto.sql         # 1 linha por batida
│               │   ├── fct_ausencia.sql      # 1 linha por dia ausente
│               │   ├── fct_jornada_diaria.sql # 1 linha por funcionário/dia
│               │   └── schema.yml            # docs + 42 tests dos marts
│               └── analytics/                # Gold de relatório (marts agregados)
│                   ├── agg_absenteismo_mensal_depto.sql  # grão mês × depto
│                   ├── agg_absenteismo_diario.sql        # grão dia × depto × cargo
│                   └── schema.yml            # docs + tests dos aggs
├── notebooks/                                # exploração futura
├── scripts/
│   └── gerar_dashboards.py                   # gera dashboards HTML interativos a partir da Gold
├── docs/
│   ├── decisions.md                          # log cronológico
│   ├── analises/                             # dashboards HTML
│   │   ├── registros_ponto_piloto.html
│   │   ├── registros_ponto_completo.html
│   │   ├── absenteismo_completo.html         # absenteísmo estático (v1)
│   │   ├── absenteismo_interativo.html       # absenteísmo interativo (gerado)
│   │   └── interjornada_curta.html           # compliance interativo (gerado)
│   └── aprendizado/                          # documentação didática
│       ├── README.md
│       ├── 01-stack-duckdb-dbt.md … 07-snapshot-scd2-experimento.md
│       ├── 08-explorando-a-gold-eda.md
│       ├── 09-dashboard-absenteismo.md
│       └── 10-dashboard-interativo.md
├── .claude/                                  # config do Claude Code (versionada)
│   ├── settings.json                         # permissões do projeto (allow/ask/deny)
│   ├── agents/                               # agentes locais (precedem o AgentSpec)
│   │   ├── README.md                         # como sobrescrever agentes do plugin
│   │   ├── workflow/                         # overrides dos agentes de fase SDD
│   │   └── custom/                           # agentes só deste projeto
│   └── sdd/                                  # artefatos do workflow SDD
│       ├── features/                         # docs de fase em andamento
│       ├── archive/                          # features encerradas
│       └── reports/
├── .vscode/
│   └── settings.json                         # protege CSVs de auto-format
├── requirements.txt                          # deps Python pinadas
└── CLAUDE.md
```

## Estado atual (2026-05-28)

✅ **Fase 0 — Geração de dados**: completa
✅ **Fase 1 — Stack + Bronze/Silver**: completa
✅ **Fase 2 — Camada Gold (modelagem dimensional)**: completa
- 644 funcionários, 139k batidas, 5.2k ausências
- 3 sources Bronze (42 tests) + 3 staging Silver (30 tests)
- 3 dims + 3 fatos em star schema; snapshot SCD2; surrogate keys; join temporal validado

🔄 **Fase 3 — Análises e dashboards interativos**: em andamento
- **EDA** da Gold com `dbt show` antes de visualizar (doc 08)
- **Camada `marts/analytics/`**: `agg_absenteismo_mensal_depto` (mês × depto) e `agg_absenteismo_diario` (dia × depto × cargo, ~7k linhas)
- Distinção **planejado (férias) vs não-planejado (falta+atestado)** como KPI de gestão
- **Dashboards HTML interativos** gerados por `scripts/gerar_dashboards.py`: `absenteismo_interativo.html` e `interjornada_curta.html` (filtros de depto/data, auto-switch depto→cargo, ordenação, modal de detalhe)
- **Evidence.dev avaliado e descartado** — optamos por HTML+Chart.js gerado (controle de layout, zero deps)
- **135+ tests passando** no `dbt build`
- Docs didáticos 08–10 adicionados

⏳ **Próximo**: tests avançados no dbt (doc 11), lineage/materialização (doc 12); possível semantic layer

## Características da base de funcionários

- **644 funcionários** em 10 departamentos
- **3 níveis hierárquicos**: topo (12) → meio (15) → base (617)
- **507 ativos**, 62 afastados, 75 desligados
- `id_gestor` com integridade referencial (Tec_Apoio tem gestão herdada de Enfermagem)
- Cohorts 2020–2025 com pesos variando por ano
- **Empresa fixa em São Paulo - SP**
- Seed fixa = 42

## Características da base de ponto

- **Período**: 2025-11-01 → 2026-04-30 (6 meses, 182 dias)
- **494 funcionários elegíveis** (ativos com admissão ≤ início)
- **4 ritmos de jornada**:

| Ritmo | Quem | Turnos |
|---|---|---|
| `admin_8h` | Adm, Faturamento, TI + topo/meio | 4 batidas seg-sex |
| `diurno_2t` | Hotelaria | manhã / tarde, sem madrugada |
| `rev_24x7` | Suprimentos, Manutenção, Assistencial, Eng. Clínica, Tec_Apoio (exceto Téc Enf) | manhã / tarde / noite (noite = 50% dos outros) |
| `rev_12x36` | Enfermagem + Téc de Enfermagem (override) | diurno / noturno, escala 1 on / 1 off |

- **Ruídos sintéticos**: atrasos, faltas, atestados, férias (30d), esquecimentos, plantões prolongados (8-13d), interjornadas curtas (5-9h)
- **Schema denormalizado**: batidas carregam `departamento`, `cargo`, `ritmo`

## Decisões importantes

Log completo em [docs/decisions.md](docs/decisions.md). Principais marcos:

- **2026-05-12** — Inicialização: repo independente, Faker pt_BR, seed=42
- **2026-05-13** — Piloto de ponto (Eng. Clínica)
- **2026-05-13** — Ajuste Tec_Apoio + base cresce 600→644
- **2026-05-13** — 4 ritmos de jornada por departamento
- **2026-05-14** — Stack analítica: DuckDB + dbt-duckdb
- **2026-05-14** — Silver + Bronze documentadas (72 tests)
- **2026-05-14** — csvkit via pipx (conflito agate com dbt)
- **2026-05-14** — Armadilha CSV (Rainbow CSV Align quebra tests)
- **2026-05-27** — Gold dimensional: 3 dims + 3 fatos, SCD2 via snapshot, 124 tests
- **2026-05-27** — Experimento prático SCD2 documentado (lab guiado em `docs/aprendizado/07-*`)
- **2026-05-28** — Fase 3: camada `marts/analytics` (aggs mensal + diário), dashboards interativos HTML gerados, Evidence.dev descartado, modal de interjornada (docs 08–10)

## Comandos essenciais

```bash
# Ambiente
cd ~/repos/hr-analytics && source .venv/bin/activate

# Regenerar dados sintéticos
python scripts/gerar_funcionarios.py
python scripts/gerar_registros_ponto.py
python scripts/gerar_funcionarios_piloto.py
python scripts/gerar_registros_ponto_piloto.py

# dbt (sempre com --profiles-dir .)
cd analytics/hr_analytics
dbt debug --profiles-dir .                       # validar config
dbt build --profiles-dir .                       # run + test
dbt build --profiles-dir . --select staging      # só staging
dbt test --profiles-dir .                        # só tests
dbt docs generate --profiles-dir .
dbt docs serve --profiles-dir . --port 8081      # docs interativos
dbt show --profiles-dir . --limit 5 --inline "SELECT * FROM {{ ref('stg_ponto') }}"

# Dashboards interativos (regenera HTML a partir da Gold; precisa do dbt build antes)
python scripts/gerar_dashboards.py

# Inspeção CSV
csvlook data/generated/funcionarios.csv --max-rows 5
csvstat data/generated/ausencias.csv
csvcut -c nome,departamento data/generated/funcionarios.csv | csvlook
```

## Armadilhas conhecidas

1. **Rainbow CSV → Align** reformata CSV e quebra tests `relationships` no Bronze. Mitigado por `.vscode/settings.json` + validação no `gerar_registros_ponto.py`. Se aparecer erro `parece estar reformatado` → regenerar o CSV.
2. **csvkit no venv quebra dbt** (conflito `agate`). Sempre instalar via `pipx install csvkit`.
3. **`dbt show --inline`** aplica LIMIT próprio — não usar LIMIT no SQL, usar `--limit N`.
4. **Path relativo das sources** funciona quando rodado do diretório do dbt; queries Python diretas no `.duckdb` exigem `cd analytics/hr_analytics` antes.

## Permissões do Claude Code

Definidas em `.claude/settings.json` (versionado — vale para qualquer clone):

| Lista | Conteúdo |
|---|---|
| `allow` | scripts geradores (nomes exatos), `dbt` (`build`/`test`/`show`/`run`/`docs generate`…), csvkit, git de leitura |
| `ask` | `git commit`/`push`, `pip`/`pipx install`, `dbt run-operation`, `dbt docs serve` |
| `deny` | `.env`, `data/generated/**`, `analytics/hr.duckdb`, `target/`, `dbt_packages/`, `rm -rf`, `push --force` |

O `deny` em `data/generated/**` é a **armadilha nº 1 virada em regra**: impede
edição direta dos CSVs (que quebraria os tests `relationships`). Leitura segue
liberada, e regenerar via script também — quem escreve é o script, não o agente.

Preferências pessoais vão em `.claude/settings.local.json`, que é ignorado pelo
git e tem precedência sobre o do projeto.

## Convenções do projeto

- **Pilotos são independentes**: cada um gera sua própria base
- **Helpers duplicados entre scripts** quando aumentam independência — decisão consciente
- **Validações via assert** ao final de cada script (FK, conflitos, contagens)
- **Schema denormalizado** em saídas (batidas carregam departamento/cargo/ritmo)
- **Dataclasses como SSOT** de schema (`Funcionario`, `Batida`, `Ausencia`)
- **Variação estocástica de ±5%** aceita em alvos de contagem
- **CSV canônico** (vírgula simples, sem padding) — proteção via VSCode local + validação script
- **Padrões de mercado por default** — sem atalhos "pra estudo"
- **Antes de alterar dashboard HTML**, perguntar: atualizar ou criar nova versão?

## Agentes úteis (vivem no AgentSpec)

- `faker-specialist` — geração de dados sintéticos
- `python-developer`, `code-cleaner`, `code-reviewer` — qualidade de código
- `schema-designer` — modelagem dimensional (relevante para Gold)
- `dbt-specialist` — boas práticas dbt (relevante para Gold)
- `data-quality-analyst` — tests avançados, expectations
- `sql-optimizer` — otimização de queries quando crescer

Para customizar um deles sem forkar o plugin, copie para `.claude/agents/` —
a versão local vence a do AgentSpec. Detalhes em `.claude/agents/README.md`.

## Cross-references

- Framework instrutor: `~/repos/agentspec/`
- Ponteiro deste projeto: `~/repos/agentspec/.user/projetos/hr-analytics.md`
- Inspiração inicial: `~/repos/test_shadowTraffic/shadowtraffic/funcionarios.json`
