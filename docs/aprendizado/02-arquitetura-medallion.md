# 02 — Arquitetura Medallion: Bronze, Silver, Gold

> Um padrão de organização de camadas de dados popularizado pela Databricks, mas usado universalmente em DE moderno.

## O problema que ela resolve

Quando você processa dados, é tentador fazer tudo em um único pipeline gigante:

```
CSV bruto → SQL gigante com 200 linhas → tabela final pra análise
```

Problemas:

- **Difícil debugar**: se um número está errado, onde está o bug? Em qual transformação?
- **Difícil reusar**: dois dashboards precisam da mesma tabela "limpa" — fica duplicado
- **Difícil testar**: como validar que cada etapa fez o que devia?
- **Difícil documentar**: o "schema final" não reflete o caminho que os dados percorreram

A solução: **separar em camadas com responsabilidades claras**.

## As três camadas

### 🥉 Bronze — "raw, mas acessível"

**Função:** copiar os dados crus pra dentro do banco analítico, sem transformar nada (ou quase nada).

**Características:**
- Mesmo schema do arquivo de origem
- Tipos podem ainda estar como string
- Nomes de coluna como vieram (não padronizados)
- Pode ter ruído, nulos, duplicatas — **não limpa nada**
- Adiciona apenas metadados técnicos (ex: `_loaded_at`, `_source_file`)

**Pra que serve:**
- Fonte da verdade do "estado bruto"
- Permite reprocessar tudo se algo mudar nas camadas seguintes
- Audit trail: você sempre pode comparar com o original

**No nosso projeto:**

```
data/generated/funcionarios.csv         →  raw.funcionarios       (Bronze)
data/generated/registros_ponto.csv      →  raw.registros_ponto    (Bronze)
data/generated/ausencias.csv            →  raw.ausencias          (Bronze)
```

#### Aside — Por que `raw.funcionarios` e não `raw_funcionarios`?

O ponto (`.`) não é apenas convenção visual — é **gramática real do SQL**. Quando você escreve:

```sql
SELECT * FROM raw.funcionarios
```

isso significa "do **schema** `raw`, pegue a **tabela** `funcionarios`". Schemas são namespaces dentro do banco. A forma completa é `catalog.schema.table` (no DuckDB, Snowflake, BigQuery), ou simplesmente `schema.table` em Postgres clássico.

**3 razões pra usar ponto (schemas), não underscore (nome achatado):**

1. **Organização**: schemas separam dados por camada/origem. Você vê listadas no banco:
   ```
   raw.funcionarios          ← Bronze
   silver.stg_funcionarios   ← Silver
   gold.dim_funcionario      ← Gold
   ```
   Com nomes achatados (`raw_funcionarios`, `stg_funcionarios`, `dim_funcionario`) tudo cai no mesmo schema — vira bagunça com 20+ tabelas.

2. **Permissões**: ambientes corporativos dão acesso por **schema**. Engenheiros leem `raw`, analistas só veem `gold`. Schemas viabilizam essa governança.

3. **Convenção da indústria**: Snowflake, BigQuery, Postgres, Databricks — todos usam `schema.table`. É como SQL "pensa".

**Como o dbt usa isso no nosso projeto:**

No `dbt_project.yml` definimos `+schema: silver` e `+schema: gold`. O dbt **cria schemas reais** no DuckDB:

```
main_silver.stg_funcionarios    ← staging (Silver, views)
main_gold.dim_funcionario       ← marts (Gold, tables)
```

(O `main_` é o schema-raiz do DuckDB. DuckDB tem hierarquia `catalog.schema.table`; o `main` é o catalog default.)

Quando referenciamos `{{ source('raw', 'funcionarios') }}`, o dbt **não cria** o schema `raw` fisicamente — porque essa source é um arquivo externo (`external_location`). É só um **nome lógico** pra você referenciar de forma organizada.

**Regra mental:**
- **`schema.tabela`** — separa contextos diferentes (camadas, origens)
- **`stg_funcionarios`** (underscore) — compõe nomes dentro do mesmo schema (prefixos `stg_`, `dim_`, `fct_`)

### 🥈 Silver — "limpo e padronizado"

**Função:** transformar Bronze em algo confiável e padronizado, mas ainda **uma tabela por entidade do mundo real**.

**Transformações típicas:**
- Tipagem correta (string `"2025-11-01"` → `DATE`)
- Padronização de nomes de coluna (snake_case)
- Limpeza: trim, lowercase em emails, remoção de duplicatas
- Validações: descarta linhas com FK órfã, dados impossíveis
- Enriquecimento simples: derivar colunas óbvias (ex: `dia_da_semana` a partir de `data`)
- **Não muda o grão** — uma linha em Bronze ainda é uma linha em Silver

**Convenção de nome:** `stg_<entidade>` (stg = staging).

**No nosso projeto:**

```
raw.funcionarios       →  stg_funcionarios       (tipos corretos, nomes limpos)
raw.registros_ponto    →  stg_ponto              (timestamp parseado, observação separada em flags booleanas)
raw.ausencias          →  stg_ausencias          (tipos corretos)
```

### 🥇 Gold — "pronto pra consumo"

**Função:** modelar para **análise**. Aqui muda o grão, agrega, junta — entrega tabelas que respondem perguntas de negócio.

**Padrões clássicos (Kimball):**

- **Dimensões** (`dim_*`): entidades de contexto — funcionário, departamento, tempo
- **Fatos** (`fct_*`): eventos/medidas — uma batida, um dia de ausência, uma jornada
- **Star schema**: fato no centro, dimensões referenciadas por FK

**No nosso projeto** (esboço, vamos refinar):

```
                  dim_funcionario
                       ↑ id_funcionario
dim_tempo  ←  fct_ponto  →  dim_departamento
               (1 linha por batida)


                  dim_funcionario
                       ↑
dim_tempo  ←  fct_jornada_diaria  (1 linha por funcionário/dia)
                  ↓
            métricas: horas_trabalhadas, atrasou, tipo_ausencia
```

`fct_jornada_diaria` é especialmente útil — agrega Bronze (batidas individuais) em Gold (1 linha por dia trabalhado), com tudo pronto pra análise.

## Como dbt suporta esse padrão

dbt **organiza models em pastas que refletem as camadas**:

```
models/
├── staging/       (Silver)
│   ├── stg_funcionarios.sql
│   ├── stg_ponto.sql
│   └── stg_ausencias.sql
└── marts/         (Gold)
    ├── core/
    │   ├── dim_funcionario.sql
    │   ├── dim_tempo.sql
    │   ├── fct_ponto.sql
    │   └── fct_jornada_diaria.sql
    └── rh/        (data marts específicos do domínio RH — futuro)
```

(Bronze geralmente fica como **source** declarado no `sources.yml`, não como model `.sql` — porque é cópia direta do CSV, sem transformação.)

## Princípios práticos

1. **Cada camada só lê da anterior**: Silver lê de Bronze, Gold lê de Silver. Nunca pula.
2. **Cada model faz uma coisa**: se o SQL passou de 50 linhas, provavelmente cabe dividir.
3. **Nomear bem importa**: `stg_*` deixa claro que é Silver; `dim_*` / `fct_*` deixam claro o papel em Gold.
4. **Testes ficam nas bordas**: schema tests no Silver garantem que a base é confiável; tests no Gold validam regras de negócio.
5. **Materializações por camada**:
   - Bronze: tabela (cópia única, raramente atualiza) ou `external` (lê CSV direto)
   - Silver: view por padrão (computa on-the-fly, sempre fresco) ou table se ficar lento
   - Gold: table (queries finais precisam ser rápidas)

## Variações que você vai ver

- **Algumas equipes chamam de "Raw / Staging / Marts"** — mesma ideia, nomes diferentes
- **Outras adicionam Platinum / Presentation** — uma camada extra pra "view final" de BI
- **Data Vault** é outra metodologia (hubs, satellites, links) — bem mais complexa, usada em empresas grandes

Para este projeto, **3 camadas (Bronze / Silver / Gold) bastam**.

## Próximo passo

Com o conceito firme, vamos pra parte prática: setup do dbt + DuckDB em [03-setup-passo-a-passo.md](03-setup-passo-a-passo.md).
