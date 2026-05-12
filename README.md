# hr-analytics

> Projeto de estudo em People Analytics — análise de dados de funcionários de uma empresa.

## Objetivo

Construir, do zero, um pipeline de análise de RH usando dados sintéticos. Projeto guiado pelo framework [AgentSpec](https://github.com/) para praticar Data Engineering com assistência de IA.

## Escopo inicial

Duas bases de dados sintéticas:

1. **Contratações** — cadastro de funcionários (admissão, cargo, salário, departamento, etc.)
2. **Registros de ponto** — batidas diárias (entrada, saída, intervalos)

Mais bases e perguntas analíticas serão adicionadas ao longo do projeto.

## Stack

A definir. Começamos gerando dados com **Faker** (Python) e decidimos a stack analítica quando entendermos melhor o shape dos dados.

## Estrutura

```text
hr-analytics/
├── data/
│   ├── raw/         # dados originais (se vierem de fontes externas)
│   └── generated/   # datasets sintéticos gerados pelo Faker
├── scripts/         # geração de dados, ETLs, utilitários
├── notebooks/       # exploração e análise
└── docs/            # decisões de design, dicionário de dados
```

## Status

Em desenvolvimento — Fase 0 (exploração).
