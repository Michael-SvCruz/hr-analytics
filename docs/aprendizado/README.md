# Aprendizado — Notas didáticas

> Pasta de documentação **didática** sobre os conceitos de Data Engineering aplicados neste projeto. Diferente de `docs/decisions.md` (que é um log cronológico de decisões), aqui o foco é **explicar o "porquê" e o "como"** de cada conceito que adotamos, na ordem em que aparece no projeto.

## Como usar esta pasta

- Cada arquivo é **autocontido**: você consegue ler em ~10-15 min e entender o tópico
- Numeração reflete a **ordem cronológica de aprendizado** (não importância)
- Sempre que possível, com **exemplos do próprio projeto** (não exemplos abstratos)
- Quando o conceito tiver implementação no repo, há link pro código

## Índice

| # | Tema | Status |
|---|---|---|
| [01](01-stack-duckdb-dbt.md) | Por que DuckDB + dbt para este projeto | ✅ |
| [02](02-arquitetura-medallion.md) | Arquitetura Medallion: Bronze, Silver, Gold | ✅ |
| [03](03-setup-passo-a-passo.md) | Setup passo-a-passo do projeto dbt | ✅ |
| [04](04-camada-silver-staging.md) | Camada Silver: staging models + tests | ✅ |
| [05](05-camada-gold-dimensional.md) | Camada Gold: star schema + SCD2 via snapshot | ✅ |
| [06](06-snapshot-scd2-conceito.md) | Snapshot e SCD2 no dbt: conceito | ✅ |
| [07](07-snapshot-scd2-experimento.md) | Experimento: SCD2 em ação (lab guiado) | ✅ |
| [08](08-explorando-a-gold-eda.md) | Explorando a Gold: análise exploratória (EDA) antes dos dashboards | ✅ |
| [09](09-dashboard-absenteismo.md) | Dashboard de absenteísmo: mart agregado + planejado vs não-planejado | ✅ |
| [10](10-dashboard-interativo.md) | Dashboard interativo: filtros, calendário, ordenação, modal e gerador | ✅ |
| [11](11-camada-semantica-metricflow.md) | Camada semântica (MetricFlow): métricas reutilizáveis | ✅ |
| 12 | Tests no dbt: schema tests e custom tests | ⏳ próximo |
| 13 | Lineage, docs e materialização | ⏳ |

## Glossário rápido (a expandir)

- **OLTP** — sistema transacional (banco que serve aplicação)
- **OLAP** — sistema analítico (banco otimizado para queries complexas)
- **ETL / ELT** — Extract-Transform-Load vs. Extract-Load-Transform (ELT é o padrão moderno)
- **Modelagem dimensional** — técnica de modelar dados pra análise (Kimball)
- **Star schema** — fato no centro, dimensões em volta
- **SCD** — Slowly Changing Dimension (técnicas de versionar mudanças em dimensões)
- **Materialização** — como o dbt persiste um model (view, table, incremental, ephemeral)
- **EDA** — Exploratory Data Analysis: inspeção exploratória dos dados antes de modelar visualizações
- **Absenteísmo planejado vs não-planejado** — férias/licenças (planejado) ≠ falta/atestado (não-planejado); o KPI de gestão é o segundo
- **Interjornada** — descanso entre jornadas; CLT exige mínimo de 11h
- **Grão (granularidade)** — nível de detalhe de uma tabela; um visual nunca é mais fino que o grão que o alimenta
- **Página auto-contida** — HTML com dados + lógica embutidos, abre sem servidor
- **Gerador de relatório** — script que lê a Gold e emite o artefato de apresentação, reprodutível quando os dados mudam
- **Camada semântica** — definição centralizada de métricas (KPIs) reutilizáveis, desacoplada de qualquer query/dashboard
- **MetricFlow** — motor de camada semântica do dbt; lê semantic models + metrics e gera o SQL da métrica no recorte pedido (CLI `mf`)
- **Measure vs Metric** — measure é a agregação base (matéria-prima); metric é o KPI nomeado e reutilizável construído sobre measures
- **Time spine** — tabela calendário com exatamente 1 linha por dia, exigida pelo MetricFlow para ancorar métricas no tempo
