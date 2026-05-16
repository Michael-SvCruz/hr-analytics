# 01 — Por que DuckDB + dbt

> Decisão tomada em 2026-05-14: adotar **DuckDB** como engine analítica e **dbt** como ferramenta de transformação.

## Contexto

Até agora geramos dados sintéticos e analisamos com Python puro (Counter, defaultdict). Funciona, mas:

- Cada análise precisa reescrever boilerplate de leitura/agregação
- Não tem **modelagem** — só agregação ad-hoc
- Não tem **testes** — se um valor estiver errado, não sabemos
- Não tem **lineage** — não dá pra ver de onde veio cada métrica
- Não tem **documentação automática** das tabelas

Stack analítica resolve isso. Mas existem muitas. Por que escolhemos essa?

## O que é DuckDB

**DuckDB** é um banco de dados analítico (OLAP) embutido. Pense em **"SQLite para analytics"**:

- Roda dentro do seu processo Python — não tem servidor
- Banco inteiro vive em um arquivo `.duckdb` (ou em memória)
- Lê CSV, Parquet, JSON direto: `SELECT * FROM 'arquivo.csv'`
- SQL ANSI completo: CTEs, window functions, joins complexos
- Otimizado para queries analíticas (colunar, vetorizado)
- Open source, escrito em C++

Comparação com outras opções:

| | DuckDB | SQLite | Postgres | Snowflake/BigQuery |
|---|---|---|---|---|
| Setup | `pip install` | `pip install` | Instalar servidor | Cloud (cartão de crédito) |
| Foco | Analítico (OLAP) | Transacional (OLTP) | Transacional | Analítico (cloud) |
| Performance em agregação | Excelente | Lenta | Boa | Excelente |
| Custo | Zero | Zero | Zero local | $$ |

**Para nosso caso (139k batidas, single-machine, aprendizado):** DuckDB é perfeito.

## O que é dbt

**dbt** (data build tool) é a ferramenta padrão da indústria para **transformação de dados via SQL**. Princípio central: **"SQL como código de software"**.

Você não escreve scripts soltos — você define **models**, e o dbt:

- Resolve dependências entre models automaticamente (DAG)
- Roda na ordem certa
- Materializa cada model (como view, table, incremental, etc.)
- Aplica testes (schema, custom)
- Gera documentação navegável com lineage
- Versiona com git

### Estrutura básica de um model dbt

Um model dbt é simplesmente um arquivo `.sql` com um `SELECT`:

```sql
-- models/staging/stg_funcionarios.sql
SELECT
    id_funcionario,
    TRIM(nome) AS nome,
    departamento,
    CAST(data_admissao AS DATE) AS data_admissao
FROM {{ source('raw', 'funcionarios') }}
WHERE situacao = 'ativo'
```

Pontos-chave:

- `{{ source('raw', 'funcionarios') }}` — referência declarativa ao CSV bruto (Jinja templating)
- O `SELECT` define o que o model **é**, não como criar
- O dbt resolve dependências: se outro model referencia este via `{{ ref('stg_funcionarios') }}`, o dbt sabe rodar este antes

## Por que DuckDB + dbt juntos

dbt precisa de um banco "rodando" pra executar SQL. Tradicionalmente: Postgres, Snowflake, BigQuery. O **`dbt-duckdb`** é um adapter que permite usar dbt com DuckDB.

Vantagens dessa combinação:

1. **Zero infra**: nada de instalar Postgres, configurar Docker, abrir conta cloud
2. **Iteração rápida**: `dbt run` leva segundos
3. **Portabilidade**: dbt é agnóstico de banco — se um dia migrar pra Snowflake, é trocar 3 linhas no `profiles.yml`
4. **Ferramentas reais**: você aprende dbt "de verdade" (refs, tests, snapshots, docs), não simulações
5. **CSV direto**: DuckDB lê os CSVs do projeto sem ETL prévio

## O que vai mudar no projeto

Antes:

```
data/generated/*.csv → script Python → resultado em CSV ou print
```

Depois:

```
data/generated/*.csv          (raw, mantém)
    ↓ source
hr.duckdb (Bronze)            (cópia tipada dos CSVs)
    ↓ stg_* models
hr.duckdb (Silver)            (limpo, tipado, padronizado)
    ↓ dim_* + fct_* models
hr.duckdb (Gold)              (pronto pra análise: star schema)
    ↓ análises ad-hoc
SQL queries / dashboard / notebook
```

Esse padrão **Bronze → Silver → Gold** é chamado de **arquitetura Medallion** — explicada no [02-arquitetura-medallion.md](02-arquitetura-medallion.md).

## Alternativas consideradas (e por que não)

- **Postgres + dbt** — produção real, mas overhead de Docker/servidor não ajuda aprendizado agora
- **DuckDB puro** (sem dbt) — perderíamos os ganhos de modelagem com refs, tests, lineage
- **Polars** — excelente, mas é DataFrame-first; aqui queremos praticar **SQL** e **modelagem dimensional**, que é o coração do DE clássico
- **pandas** — fica difícil escalar pra modelagem com mais de 2-3 tabelas e expressar dependências

## Quando trocaríamos de stack

- **Dados > 10 GB ou multi-máquina** → Spark / Databricks
- **Múltiplos analistas concorrentes querendo BI** → Snowflake / BigQuery
- **Streaming (eventos em tempo real)** → Flink / Kafka
- **Time grande quer governança/RBAC** → ferramenta cloud

Pra um projeto de aprendizado individual com dados <1 GB, **DuckDB + dbt é o sweet spot** entre simplicidade e práticas reais.

## Próximos passos

- Ler [02-arquitetura-medallion.md](02-arquitetura-medallion.md)
- Instalar `duckdb` e `dbt-duckdb`
- Inicializar projeto dbt
- Continuar em [03-setup-passo-a-passo.md](03-setup-passo-a-passo.md)
