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
| 05 | Camada Gold: modelos dimensionais (dim/fct) | ⏳ próximo |
| 06 | Modelagem dimensional: dim e fct (camada Gold) | ⏳ |
| 07 | Tests no dbt: schema tests e custom tests | ⏳ |
| 08 | Lineage, docs e materialização | ⏳ |

## Glossário rápido (a expandir)

- **OLTP** — sistema transacional (banco que serve aplicação)
- **OLAP** — sistema analítico (banco otimizado para queries complexas)
- **ETL / ELT** — Extract-Transform-Load vs. Extract-Load-Transform (ELT é o padrão moderno)
- **Modelagem dimensional** — técnica de modelar dados pra análise (Kimball)
- **Star schema** — fato no centro, dimensões em volta
- **SCD** — Slowly Changing Dimension (técnicas de versionar mudanças em dimensões)
- **Materialização** — como o dbt persiste um model (view, table, incremental, ephemeral)
