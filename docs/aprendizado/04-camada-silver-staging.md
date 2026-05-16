# 04 — Camada Silver: staging models + tests

> Construímos a Silver — os 3 staging models que limpam, tipam e enriquecem os dados brutos do Bronze. E adicionamos 30 tests automáticos.

## O que está pronto

```
models/staging/
├── sources.yml         # Bronze (declaração das fontes)
├── schema.yml          # docs + tests dos staging models
├── stg_funcionarios.sql
├── stg_ponto.sql
└── stg_ausencias.sql
```

Resultado:

- **3 views** materializadas em `main_silver` no DuckDB
- **30 testes automáticos** rodando (not_null, unique, accepted_values, relationships)
- **100% passando** — base validada

## Conceitos novos introduzidos

### CTEs (Common Table Expressions)

Cada model é organizado com `WITH ... AS (...)` em vez de subselects aninhados. Estrutura padrão:

```sql
WITH source AS (
    SELECT * FROM {{ source('raw', 'X') }}
),

cleaned AS (
    SELECT
        TRIM(col1) AS col1,
        CAST(col2 AS DATE) AS col2,
        ...
    FROM source
)

SELECT * FROM cleaned
```

**Por que CTEs:**
- Lê linearmente (de cima pra baixo)
- Cada estágio tem responsabilidade clara
- Fácil de inspecionar com `dbt show` rodando até uma CTE específica
- Convenção amplamente adotada na comunidade dbt

### Funções de limpeza

| Função | Quando usar | Exemplo |
|---|---|---|
| `TRIM(x)` | Remover espaços laterais — nossos CSVs vieram padded | `TRIM(nome)` |
| `LOWER(x)` | Padronizar case (emails, códigos) | `LOWER(email)` |
| `NULLIF(x, '')` | Converter string vazia para NULL | `NULLIF(data_deslig, '')` |
| `CAST(x AS T)` | Tipagem dura — falha se não couber | `CAST(salario AS DECIMAL)` |
| `TRY_CAST(x AS T)` | Tipagem segura — retorna NULL se falhar | `TRY_CAST(data AS DATE)` |

**Padrão clássico** para colunas opcionais (nullable):

```sql
TRY_CAST(NULLIF(TRIM(data_desligamento), '') AS DATE)
```

Lê de dentro pra fora: trim espaços → vazio vira NULL → tenta cast → se falhar, NULL.

### Tipagem automática do DuckDB

Quando lemos o CSV, **DuckDB tenta inferir tipos**. No nosso caso:

| Coluna original | Detectado | Por quê |
|---|---|---|
| `data_admissao` | DATE | Formato YYYY-MM-DD detectado |
| `data_referencia` | DATE | idem |
| `timestamp` | TIMESTAMP | Formato YYYY-MM-DD HH:MM:SS |
| `data` (ausencias) | DATE | idem |
| `salario` | VARCHAR | **Espaço em branco no CSV quebrou a detecção** |
| `data_desligamento` | VARCHAR | **Valores vazios pra ativos quebraram a detecção** |

**Lição:** detecção automática é boa, mas **não confie cegamente**. Sempre rode `DESCRIBE` no source pra ver o que veio. Onde não detectou direito, force o cast na Silver.

### Decomposição de campos compostos

A coluna `observacao` no CSV bruto tem formato:

```
""                                  (vazio = sem ruído)
"atraso_8min"                       (atraso simples)
"plantao_extra"                     (plantão prolongado)
"interjornada_curta"                (descanso < 9h)
"atraso_11min;plantao_extra"        (combinações via ';')
```

Em SQL, lidar com isso direto é doloroso (`LIKE` + `IF` em cada query). Na Silver **decompomos em flags + valor**:

```sql
observacao_raw LIKE '%atraso_%'            AS tem_atraso,
observacao_raw LIKE '%plantao_extra%'      AS eh_plantao_extra,
observacao_raw LIKE '%interjornada_curta%' AS eh_interjornada_curta,
TRY_CAST(regexp_extract(observacao_raw, 'atraso_(\d+)min', 1) AS INT) AS atraso_minutos
```

Agora qualquer query downstream consulta colunas tipadas:

```sql
-- Antes (penoso):
SELECT * FROM raw.registros_ponto
WHERE observacao LIKE '%atraso_%' AND CAST(SPLIT_PART(...) AS INT) > 10;

-- Depois (limpo):
SELECT * FROM stg_ponto
WHERE atraso_minutos > 10;
```

**Princípio geral:** **transformações de parsing acontecem uma vez na Silver, não em cada análise.**

### `{{ ref(...) }}` vs `{{ source(...) }}`

Já vimos `{{ source('raw', 'funcionarios') }}` (referência ao Bronze).
Agora introduzimos `{{ ref('stg_funcionarios') }}` (referência a outro model dbt).

**Diferença:**
- `source` → tabela externa não-gerenciada pelo dbt (CSV, tabela de aplicação, etc.)
- `ref` → outro model dentro do projeto dbt

Quando você usa `ref`, o dbt **automaticamente sabe a ordem de execução**. Por exemplo:

```sql
-- stg_ponto.sql usa source raw.registros_ponto
-- dim_funcionario.sql usa ref('stg_funcionarios')
```

O dbt descobre: `stg_funcionarios` precisa rodar antes de `dim_funcionario`. Isso forma o **DAG de dependências** — gráfico de execução que o dbt resolve sozinho.

## Tests automáticos: as 4 categorias usadas

dbt tem 4 tests **out-of-the-box** (chamados de "generic tests"). Aplicamos todos no `schema.yml`:

### 1. `not_null`

Garante que a coluna não tem NULLs.

```yaml
columns:
  - name: id_funcionario
    data_tests:
      - not_null
```

**Quando usar:** sempre em chaves primárias e foreign keys. Em colunas de negócio críticas (departamento, situação, valor de transação).

### 2. `unique`

Garante que não há duplicatas.

```yaml
columns:
  - name: id_funcionario
    data_tests:
      - unique
```

**Quando usar:** em chaves primárias (PK = `not_null` + `unique`). Em códigos de negócio que devem ser únicos (CPF, email).

### 3. `accepted_values`

Restringe valores possíveis (enum).

```yaml
columns:
  - name: situacao
    data_tests:
      - accepted_values:
          values: ['ativo', 'afastado', 'desligado']
```

**Quando usar:** em colunas categóricas conhecidas. Pega rapidamente quando um valor inesperado aparece ("desligaedo" digitado errado, por exemplo).

### 4. `relationships`

Valida integridade referencial (FK).

```yaml
columns:
  - name: id_funcionario
    data_tests:
      - relationships:
          to: ref('stg_funcionarios')
          field: id_funcionario
```

**Quando usar:** em toda coluna que é FK pra outra tabela. Pega chaves órfãs (apontando pra registro que não existe).

### Como o dbt roda os tests

```bash
dbt test --profiles-dir .                    # roda todos os tests
dbt test --profiles-dir . --select stg_ponto # só os de um model
dbt build --profiles-dir .                   # run + test em sequência
```

Cada test vira uma **query SQL** que retorna 0 linhas se passou, N linhas se falhou. Lindo na simplicidade — você consegue inspecionar o que cada test faz olhando em `target/compiled/.../tests/`.

**Resultado da execução completa:**

```
PASS=33 WARN=0 ERROR=0 SKIP=0
```

3 models materializados + 30 tests executados em **1.4 segundos**. Isso é o tipo de feedback rápido que torna dbt produtivo.

## Padrões de naming aplicados

- **`stg_<entidade>`** — staging models (Silver). Sempre prefixo `stg_`.
- **`<entidade>`** singular ou plural seguindo a fonte. Aqui mantivemos plural (`funcionarios`, `ausencias`) por já vir assim do CSV. Convenção comum também é singular (`stg_funcionario`).
- **Colunas em snake_case** sempre.
- **Renomeação intencional**: `timestamp` (coluna original) → `momento` (no stg_ponto). Por quê? `timestamp` é palavra reservada em SQL e dá dor de cabeça (precisa escapar com aspas duplas). `momento` é mais expressivo e nunca conflita.

## Materialização: por que view aqui

No `dbt_project.yml`:

```yaml
models:
  hr_analytics:
    staging:
      +materialized: view
```

Staging models são **views** — não persistem dados, recomputam a cada query. Vantagens:

- **Sempre sincronizado** com a fonte (qualquer mudança em Bronze aparece imediato)
- **Zero custo de espaço** (não copia)
- **Iteração rápida** durante desenvolvimento

Trade-off: cada query downstream paga o custo de re-aplicar as transformações. Pra Silver (que só faz tipagem leve) isso é desprezível. Se uma view Silver ficasse lenta (parsing complexo, regex pesado), trocaríamos pra `table`.

## Estado do projeto após Silver

```
data/generated/*.csv                      (Bronze: arquivos físicos)
   ↓
{{ source('raw', X) }}                   (Bronze: declarado em sources.yml)
   ↓ TRIM, CAST, parsing, flags
main_silver.stg_funcionarios   ← view    (Silver, ok)
main_silver.stg_ponto          ← view    (Silver, ok)
main_silver.stg_ausencias      ← view    (Silver, ok)
   ↓ próximo: dim_* e fct_*
main_gold.dim_funcionario      ← table
main_gold.dim_tempo            ← table
main_gold.fct_ponto            ← table
main_gold.fct_jornada_diaria   ← table
```

## Verificação rápida

Pra inspecionar uma view Silver sem abrir notebook:

```bash
cd analytics/hr_analytics
dbt show --profiles-dir . --limit 5 --inline \
  "SELECT * FROM {{ ref('stg_funcionarios') }} WHERE nivel = 'topo'"
```

Pra ver schemas/tabelas criadas no banco:

```bash
duckdb ../hr.duckdb -c "SHOW ALL TABLES"
```

## Próximo passo

Camada Gold: modelagem dimensional com `dim_*` e `fct_*` — onde os dados ficam prontos pra responder perguntas de negócio.
