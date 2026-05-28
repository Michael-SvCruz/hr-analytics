# 05 — Camada Gold: modelagem dimensional (star schema + SCD2)

> Construímos a Gold — 3 dimensões + 3 fatos em star schema, com SCD Type 2 em `dim_funcionario` via snapshot do dbt. **124 testes passando**.

## O que está pronto

```
analytics/hr_analytics/
├── snapshots/
│   └── snap_funcionarios.sql         # SCD2 (estratégia 'check')
├── models/marts/core/
│   ├── dim_data.sql                  # calendário
│   ├── dim_departamento.sql          # 10 deptos + grupo
│   ├── dim_funcionario.sql           # SCD2, lê do snapshot
│   ├── fct_ponto.sql                 # 1 linha por batida
│   ├── fct_ausencia.sql              # 1 linha por dia ausente
│   ├── fct_jornada_diaria.sql        # 1 linha por funcionário/dia (agregado)
│   └── schema.yml                    # testes + docs
└── packages.yml                      # dbt_utils
```

Resultado materializado em `main_gold`:

| Modelo | Tipo | Linhas |
|---|---|---|
| `dim_data` | dim | 2.922 |
| `dim_departamento` | dim | 10 |
| `dim_funcionario` | dim (SCD2) | 644 |
| `fct_ponto` | fato transacional | 139.257 |
| `fct_ausencia` | fato transacional | 5.193 |
| `fct_jornada_diaria` | fato agregado | 60.333 |

## Por que star schema

A pergunta de negócio típica é **"métrica X por dimensão Y no período Z"**: "horas trabalhadas por departamento em abril", "atraso médio por cargo no Q1", "absenteísmo por nível em 2026".

Star schema responde isso eficientemente porque separa:

- **Fatos** — eventos numéricos (batidas, ausências, jornadas). Muitas linhas, poucas colunas.
- **Dimensões** — atributos descritivos (quem, quando, onde). Poucas linhas, muitas colunas.

O join é sempre fato → dim via **surrogate key**. SQL fica legível e o engine consegue otimizar agressivamente (broadcast das dims pequenas).

## Conceitos novos introduzidos

### 1. Surrogate Keys (SK)

PK do fato **não é** a chave de negócio (id_funcionario UUID). É uma SK gerada — um hash estável das colunas que definem a versão da entidade.

```sql
{{ dbt_utils.generate_surrogate_key(['id_funcionario', 'dbt_valid_from']) }} AS sk_funcionario
```

**Por que SK em vez do UUID original?**
- Permite versionar a mesma entidade (SCD2): mesmo `id_funcionario`, SKs diferentes para versões diferentes.
- Independente da fonte: se trocarmos o gerador de UUID amanhã, a SK fica estável.
- Padrão Kimball — todo data warehouse sério usa.

### 2. Dimensão Calendário (`dim_data`)

Geramos in-SQL com `generate_series`, sem seed:

```sql
WITH calendario AS (
    SELECT CAST(range AS DATE) AS data
    FROM range(DATE '2020-01-01', DATE '2028-01-01', INTERVAL 1 DAY)
)
SELECT
    CAST(strftime(data, '%Y%m%d') AS INTEGER) AS data_key,
    data,
    EXTRACT(YEAR FROM data) AS ano,
    ...
```

**Truque do `data_key INT YYYYMMDD`:**

`2026-05-19` vira `20260519`. Vantagens:
- Legível: você bate o olho e sabe a data.
- Ordenável como número: `WHERE data_key BETWEEN 20260101 AND 20260131`.
- FK natural no fato: não precisa joinar com `dim_data` só pra filtrar por mês.

### 3. SCD Type 2 via dbt snapshot

**O problema:** salário, cargo, departamento de um funcionário mudam ao longo do tempo. Se em janeiro o João era Enfermeiro e em junho virou Gestor, e a gente fizer SCD Type 1 (sobrescreve), perdemos a história. Um relatório de "custo de folha por departamento em jan" passa a contar João como Gestor, errado.

**A solução** — manter todas as versões, marcando a janela de validade:

| id_funcionario | nome | cargo | scd_valid_from | scd_valid_to | eh_versao_atual |
|---|---|---|---|---|---|
| 42 | João | Enfermeiro | 2024-01-01 | 2026-06-01 | false |
| 42 | João | Gestor | 2026-06-01 | NULL | true |

**Como o dbt automatiza isso:**

```sql
-- snapshots/snap_funcionarios.sql
{% snapshot snap_funcionarios %}
{{ config(
    target_schema='snapshots',
    unique_key='id_funcionario',
    strategy='check',
    check_cols=['cargo', 'nivel', 'departamento', 'salario', 'situacao', 'data_desligamento']
) }}
SELECT * FROM {{ ref('stg_funcionarios') }}
{% endsnapshot %}
```

Cada `dbt snapshot` compara as `check_cols` da fonte com o snapshot anterior. Mudou? Fecha a linha antiga (`dbt_valid_to = agora`) e abre uma nova. Não mudou? Nada acontece.

`dim_funcionario` lê do snapshot e expõe a janela como `scd_valid_from` / `scd_valid_to`.

### 4. Bootstrap da janela temporal

**Problema sutil:** o snapshot inicial registra `dbt_valid_from = momento que rodei dbt snapshot` (ex: 2026-05-19). Mas os fatos têm eventos de 2024 e 2025! Se eu joinar `evento_data BETWEEN scd_valid_from AND scd_valid_to`, **zero linhas casam**.

**Solução padrão:** para a 1ª versão de cada funcionário, reescrever `scd_valid_from` para `data_admissao`:

```sql
CASE
    WHEN ROW_NUMBER() OVER (
        PARTITION BY id_funcionario ORDER BY dbt_valid_from
    ) = 1
    THEN CAST(data_admissao AS TIMESTAMP)
    ELSE CAST(dbt_valid_from AS TIMESTAMP)
END AS scd_valid_from
```

Assim a primeira versão cobre todo o histórico do funcionário, e versões subsequentes (capturadas em snapshots futuros) mantêm a janela real.

Em projeto de produção isso seria feito uma vez na carga inicial. Aqui, como `dim_funcionario` é `table` recriada a cada `dbt run`, o ajuste vive no SQL do model.

### 5. Join temporal fato ↔ dim SCD2

Para cada batida de ponto, qual versão de `dim_funcionario` usar? A que estava valendo na data do evento:

```sql
LEFT JOIN dim_funcionario f
    ON p.id_funcionario = f.id_funcionario
   AND p.data_referencia >= CAST(f.scd_valid_from AS DATE)
   AND p.data_referencia <  COALESCE(CAST(f.scd_valid_to AS DATE), DATE '9999-12-31')
```

Três condições:
1. Mesmo funcionário (business key).
2. Evento depois do início da validade.
3. Evento antes do fim da validade (ou sem fim → versão atual).

O `COALESCE(..., '9999-12-31')` resolve elegantemente o caso da versão atual (NULL).

**Validação:** 0 NULLs em `sk_funcionario` em 144k linhas de fato — toda batida e ausência casou com a versão correta.

### 6. Grão do fato

Cada fato declara explicitamente seu **grão** (o que cada linha representa):

| Fato | Grão | Implicação |
|---|---|---|
| `fct_ponto` | 1 batida | `SUM(qtd_batidas)` não faz sentido — conte linhas |
| `fct_ausencia` | 1 dia ausente | `SUM(qtd_dias_ausentes)` = total de dias perdidos |
| `fct_jornada_diaria` | 1 funcionário/dia | `AVG(horas_trabalhadas)` = média diária |

Grão errado é a maior fonte de bug em data warehouse. Por isso o `schema.yml` trava:

```yaml
- name: fct_jornada_diaria
  data_tests:
    - dbt_utils.unique_combination_of_columns:
        combination_of_columns: [sk_funcionario, data]
```

Se algum bug duplicar linhas, o teste pega.

### 7. Fato agregado vs transacional

- **Transacional** (`fct_ponto`, `fct_ausencia`) — uma linha por evento original. Máxima granularidade, máxima flexibilidade.
- **Agregado** (`fct_jornada_diaria`) — consolida múltiplos eventos numa linha por dia. Perde detalhe, ganha velocidade e clareza analítica.

Mantemos os dois. Análises de baixo nível ("a que horas o pessoal bate ponto?") usam transacional. Dashboards executivos ("absenteísmo mensal por depto") usam agregado.

## Testes adicionados (42)

Distribuição:

| Tipo de teste | Quantidade | Onde |
|---|---|---|
| `not_null` | 17 | SKs, business keys, métricas críticas |
| `unique` | 5 | SKs das dims, IDs dos fatos transacionais |
| `relationships` | 10 | Todas FKs fato → dim |
| `accepted_values` | 3 | `grupo_departamento`, `tipo_ausencia`, `status_dia` |
| `accepted_range` | 2 | `mes` 1-12, `horas_trabalhadas` 0-24 |
| `unique_combination_of_columns` | 1 | Grão de `fct_jornada_diaria` |

Total do projeto: **124 testes passando**.

## Comandos úteis

```bash
# Atualizar snapshot (capturar mudanças se houver)
dbt snapshot

# Reconstruir só os marts
dbt run --select marts

# Rodar tudo (sources → silver → snapshot → gold → tests)
dbt build

# Inspecionar uma versão SCD2 específica
duckdb analytics/hr.duckdb -c "
  SELECT id_funcionario, cargo, salario, scd_valid_from, scd_valid_to, eh_versao_atual
  FROM main_gold.dim_funcionario
  WHERE id_funcionario = '<algum-uuid>'
  ORDER BY scd_valid_from
"
```

## Estado do projeto após Gold

```
data/generated/*.csv                                    (Bronze: arquivos)
   ↓
{{ source('raw', X) }}                                  (Bronze: declarado)
   ↓ TRIM, CAST, parsing
main_silver.stg_funcionarios / stg_ponto / stg_ausencias  (Silver: 3 views)
   ↓                            ↓
snapshots.snap_funcionarios     │                       (SCD2 store)
   ↓                            ↓
main_gold.dim_funcionario       │                       (3 dims)
main_gold.dim_data              │
main_gold.dim_departamento      │
                                ↓
                       main_gold.fct_ponto              (3 fatos)
                       main_gold.fct_ausencia
                       main_gold.fct_jornada_diaria
```

## Quando voltar pra cá

Conceitos desta camada vão se repetir em **todo** data warehouse que você tocar profissionalmente:

- Star schema é o vocabulário comum entre data engineer, analytics engineer e analista.
- SCD2 aparece em qualquer entidade que evolui no tempo (cliente, produto, funcionário, contrato).
- Surrogate keys com hash são padrão em dbt/Snowflake/BigQuery.
- Grão é a primeira pergunta em code review de qualquer fato.

## Próximo passo

**Fase 3 — análises e dashboards** sobre a Gold:

- Dashboard de absenteísmo por departamento usando `fct_jornada_diaria`.
- Visão de jornada (horas + atraso + ausência) com Chart.js.
- Eventualmente: expor a Gold via semantic layer (dbt Semantic Layer ou Cube) pra padronizar métricas entre consumidores.
