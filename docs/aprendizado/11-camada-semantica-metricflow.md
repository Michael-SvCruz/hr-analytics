# 11 — Camada semântica (MetricFlow): métricas reutilizáveis

> Como definir um KPI **uma vez** e consumi-lo com o mesmo significado em qualquer recorte — sem reescrever o cálculo em cada query, dashboard ou planilha.

---

## O problema que a camada semântica resolve

Até o doc 10, cada análise carregava a sua **própria definição de KPI** dentro do SQL ou do JavaScript do dashboard. Repare onde "absenteísmo não-planejado" foi definido neste projeto:

- No mart `agg_absenteismo_mensal_depto.sql` (soma de `falta + atestado` / total).
- De novo no mart `agg_absenteismo_diario.sql`.
- De novo no JS do dashboard (`scripts/gerar_dashboards.py`, função `taxa()`).

Três lugares, três cópias da mesma regra. Se amanhã a gestão decidir que "suspensão" também conta como não-planejado, são **três edições** — e se uma escapar, dois números divergem e ninguém confia no relatório. Esse é o clássico problema de **métricas inconsistentes**: a mesma palavra ("absenteísmo") com cálculos diferentes espalhados pelo projeto.

A **camada semântica** centraliza a definição. Você descreve:

- **measures** (agregações base: "soma de dias não-planejados");
- **metrics** (KPIs nomeados: "taxa de absenteísmo não-planejado");
- **dimensions/entities** (por onde cortar: departamento, cargo, mês).

…e qualquer consumidor pede a métrica **pelo nome**, escolhendo o recorte na hora. O cálculo mora num lugar só.

---

## MetricFlow: a camada semântica do dbt

O dbt entrega isso via **MetricFlow** — um motor que lê os _semantic models_ + _metrics_ que você declara em YAML e **gera o SQL** da métrica no recorte pedido. Você nunca escreve o `GROUP BY`: descreve o modelo e pede `mf query --metrics ... --group-by ...`.

```text
   YAML (semantic_models + metrics)          você pede
   ┌───────────────────────────────┐     ┌──────────────────────────┐
   │ measure: dias_nao_planejado   │     │ mf query                 │
   │ metric : taxa_absenteismo     │ ──► │  --metrics taxa_absent.. │
   │ entity : departamento         │     │  --group-by depto, mês   │
   └───────────────────────────────┘     └──────────────────────────┘
                  │                                   │
                  └──────────► MetricFlow gera o SQL ◄┘
                                       │
                                  DuckDB (Gold)
```

### Três blocos de um semantic model

| Bloco | O que é | Exemplo no projeto |
|---|---|---|
| **entities** | chaves de join (como os modelos se conectam) | `funcionario` (sk), `departamento` (sk) |
| **dimensions** | por onde fatiar | `nome_departamento`, `cargo`, `data` (tempo) |
| **measures** | agregação base (a "matéria-prima" da métrica) | `dias_nao_planejado = sum(...)` |

Métricas se apoiam nas measures. Os tipos que usamos:

- **simple** — expõe uma measure direta (`dias_trabalhados`).
- **ratio** — numerador / denominador (`taxa = dias_nao_planejado / dias_jornada`). Retorna **fração** (0,03 = 3%).
- **derived** — expressão sobre outras métricas (`taxa * 100` → percentual).

---

## Como ficou neste projeto

Tudo vive em [`models/semantic/`](../../analytics/hr_analytics/models/semantic/):

- [`semantic_models.yml`](../../analytics/hr_analytics/models/semantic/semantic_models.yml) — 3 semantic models
- [`metrics.yml`](../../analytics/hr_analytics/models/semantic/metrics.yml) — 13 métricas

### O fato central: `jornada_diaria`

Construído sobre `fct_jornada_diaria` (1 linha por funcionário/dia — o fato mais rico da Gold, doc 05). É dele que sai quase tudo:

```yaml
semantic_models:
  - name: jornada_diaria
    model: ref('fct_jornada_diaria')
    defaults:
      agg_time_dimension: data         # eixo de tempo padrão das métricas
    entities:
      - name: funcionario              # join p/ dim_funcionario (sk_funcionario)
        type: foreign
        expr: sk_funcionario
      - name: departamento             # join p/ dim_departamento (sk_departamento)
        type: foreign
        expr: sk_departamento
    dimensions:
      - name: data
        type: time
        type_params: { time_granularity: day }
      - name: status_dia
        type: categorical
    measures:
      - name: dias_jornada             # denominador das taxas
        agg: sum
        expr: "1"
      - name: dias_nao_planejado       # numerador do KPI de gestão
        agg: sum
        expr: "case when tipo_ausencia in ('falta','atestado') then 1 else 0 end"
```

A regra do absenteísmo não-planejado agora existe **num único lugar** (a measure `dias_nao_planejado`). O dashboard, um relatório novo, uma consulta ad-hoc — todos puxam a mesma definição.

### As dimensões viram semantic models também

`dim_funcionario` e `dim_departamento` ganham seus próprios semantic models só para **emprestar dimensões de recorte** (cargo, nível, situação, nome do departamento) e habilitar o join. É assim que `mf query` consegue agrupar uma métrica do fato por `nome_departamento` mesmo o nome morando na dimensão.

### A métrica reutilizável

```yaml
metrics:
  - name: taxa_absenteismo_nao_planejado
    label: Taxa de absenteísmo não-planejado
    type: ratio
    type_params:
      numerator: dias_nao_planejado
      denominator: dias_jornada

  - name: taxa_absenteismo_nao_planejado_pct   # derived: vira pontos percentuais
    label: Absenteísmo não-planejado (%)
    type: derived
    type_params:
      expr: taxa * 100
      metrics:
        - name: taxa_absenteismo_nao_planejado
          alias: taxa
```

---

## Time spine: o calendário que o MetricFlow exige

Para ancorar métricas no tempo (totais por mês, métricas cumulativas), o MetricFlow precisa de um **time spine** — uma tabela com **exatamente uma linha por dia**, sem buracos. Nós já tínhamos isso: a `dim_data` (doc 05). Bastou declará-la em [`marts/core/schema.yml`](../../analytics/hr_analytics/models/marts/core/schema.yml):

```yaml
  - name: dim_data
    time_spine:
      standard_granularity_column: data
    columns:
      - name: data
        granularity: day
```

Sem isso, qualquer agrupamento por `metric_time` falha. Com isso, `--group-by metric_time__month` "simplesmente funciona".

---

## Usando: o CLI `mf`

O profile do projeto é local ao repo, então o `mf` precisa saber onde achá-lo:

```bash
cd ~/repos/hr-analytics && source .venv/bin/activate
cd analytics/hr_analytics
export DBT_PROFILES_DIR=.          # profile local (mesmo motivo do --profiles-dir no dbt)

# 1) Validar toda a camada semântica (inclusive contra o banco)
mf validate-configs

# 2) Listar o que está disponível
mf list metrics
mf list dimensions --metrics taxa_absenteismo_nao_planejado_pct

# 3) Consultar — o KPI por departamento, do pior pro melhor
mf query \
  --metrics taxa_absenteismo_nao_planejado_pct,horas_medias_dia_trabalhado \
  --group-by departamento__nome_departamento \
  --order -taxa_absenteismo_nao_planejado_pct

# 4) Tendência mensal (usa o time spine)
mf query --metrics taxa_absenteismo_nao_planejado_pct --group-by metric_time__month

# 5) Com filtro: headcount só de ativos, por nível
mf query --metrics headcount --group-by funcionario__nivel \
  --where "{{ Dimension('funcionario__situacao') }} = 'ativo'"

# Ver o SQL gerado (ótimo pra aprender) — adicione:
mf query --metrics headcount --group-by funcionario__nivel --explain
```

### Sintaxe de recorte (pega quem está começando)

- Dimensão de uma dimensão joinada: **`entidade__dimensao`** → `departamento__nome_departamento`.
- Tempo: **`metric_time__<grão>`** → `metric_time__month`, `metric_time__day`.
- Filtro: Jinja com `{{ Dimension('...') }}` — não é SQL puro.

---

## A prova: os números batem

Rodando a query (3) acima, o ranking de absenteísmo não-planejado tem **TI no topo (3,23%)** — exatamente o insight que o dashboard do doc 09/10 já mostrava ("quem mais falta sem planejar é TI"). E o `headcount` de ativos soma **507** (482 base + 13 meio + 12 topo), batendo com a base conhecida.

Isso é o ponto inteiro da camada semântica: **a mesma definição produz o mesmo número** no dashboard JS, no mart SQL e no `mf query`. A diferença é que agora existe **uma fonte da verdade** para o cálculo, não três cópias.

---

## Quando usar (e quando não)

✅ **Use** quando:
- O mesmo KPI é consumido por vários lugares (dashboards, BI, planilhas, ad-hoc).
- A definição da métrica é "política da empresa" e precisa ser consistente.
- Você quer cortar o KPI por muitas dimensões sem escrever um mart por combinação.

⚠️ **Não precisa** quando:
- É um número único, usado uma vez, num lugar só (um `SELECT` resolve).
- O projeto não tem o problema de definições divergentes.

Neste projeto a camada semântica **convive** com os marts `agg_*`: os marts continuam ótimos como fonte pré-agregada e estável para os dashboards estáticos; a camada semântica é a fonte da verdade da **definição** e o jeito flexível de explorar recortes novos sem criar um mart pra cada um.

---

## Pegadinhas que encontramos (registradas pra não repetir)

1. **`label` é obrigatório** em toda métrica nesta versão do dbt — sem ele, `dbt parse` falha.
2. **Razão (`ratio`) referencia métricas, não measures** — `dias_nao_planejado` precisou existir como métrica `simple` antes de ser usado como numerador.
3. **Nome de elemento tem tipo único global** — não dá pra ter `departamento` como _entity_ e _dimension_ ao mesmo tempo. A dimensão de nome do depto no funcionário virou `departamento_func`.
4. **Toda measure precisa de eixo de tempo** — o `headcount` (sobre `dim_funcionario`, que não tem data de jornada) usa `data_admissao` como `agg_time_dimension`.
5. **Sem time spine, nada de `metric_time`** — declarar a `dim_data` como `time_spine` foi pré-requisito.

---

## Resumo

| Conceito | O que é |
|---|---|
| **Semantic model** | descreve uma tabela em entities + dimensions + measures |
| **Measure** | agregação base (matéria-prima); precisa de `agg_time_dimension` |
| **Metric** | KPI nomeado e reutilizável: `simple`, `ratio` ou `derived` |
| **Time spine** | calendário 1-linha-por-dia (nossa `dim_data`) que ancora o tempo |
| **`mf query`** | pede a métrica pelo nome e escolhe o recorte; o SQL é gerado |
| **Ganho** | definição única → números consistentes em todo lugar |

**Próximo:** [12 — Tests no dbt: schema tests e custom tests](12-tests-no-dbt.md).
