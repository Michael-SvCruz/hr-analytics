# 08 — Explorando a Gold: análise exploratória antes dos dashboards

> Antes de construir qualquer dashboard, exploramos a camada Gold com queries ad-hoc pra **entender as distribuições, validar se os dados fazem sentido e descobrir quais análises valem a pena**. Este é o passo de EDA (Exploratory Data Analysis) — barato, rápido e quase sempre pulado por quem tem pressa.

## Por que explorar antes de visualizar

A tentação é ir direto pro dashboard. Mas dashboard é caro de construir e caro de refazer. EDA é o contrário: uma query custa segundos e te diz se a análise tem sustentação nos dados.

O objetivo da exploração é responder três perguntas:

1. **Os dados fazem sentido?** (sanity check — valores plausíveis, sem buracos)
2. **Qual a forma das distribuições?** (onde está a massa, onde estão os outliers)
3. **Que história os dados contam?** (quais cortes geram insight de verdade)

Só depois disso decidimos *o que* visualizar — e o dashboard nasce já sabendo onde olhar.

## Ferramenta usada: `dbt show --inline`

Toda a exploração usou um único comando, sem escrever nenhum arquivo:

```bash
cd analytics/hr_analytics
dbt show --profiles-dir . --limit 20 --inline "
SELECT ... FROM {{ ref('fct_jornada_diaria') }} GROUP BY ... "
```

**Por que `dbt show` e não DuckDB direto?**

- Resolve o `{{ ref(...) }}` — você consulta o model pelo nome lógico, não pelo caminho físico da tabela. Se a materialização mudar (view → table), a query continua valendo.
- Usa exatamente a mesma conexão e contexto do dbt — zero divergência entre "o que eu explorei" e "o que o pipeline produz".
- Descartável por natureza: nada é salvo, então não polui o repo com scripts de exploração.

**Armadilha (já documentada):** `dbt show` aplica um `LIMIT` próprio. Não escreva `LIMIT` no SQL — use a flag `--limit N`.

## O alvo: `fct_jornada_diaria`

Focamos no fato agregado porque ele é o **mais valioso pra análise de RH**: 1 linha por (funcionário, dia), consolidando ponto e ausência. Responde direto "quantas horas X trabalhou?", "qual o absenteísmo do depto Y?", "atraso médio por mês?" sem precisar agregar batidas cruas.

Grão e volume: **60.333 dias** de jornada, 494 funcionários elegíveis, período nov/2025 → abr/2026.

## As queries e o que cada uma revelou

### 1. Visão geral — distribuição de `status_dia`

```sql
SELECT status_dia, COUNT(*) AS dias,
       ROUND(100.0*COUNT(*)/SUM(COUNT(*)) OVER (),1) AS pct,
       ROUND(AVG(horas_trabalhadas),2) AS h_med,
       ROUND(AVG(minutos_atraso),1) AS atraso_med
FROM {{ ref('fct_jornada_diaria') }}
GROUP BY status_dia ORDER BY dias DESC
```

| status_dia | dias  | pct  | h_med | atraso_med |
|------------|-------|------|-------|------------|
| trabalhado | 55140 | 91,4 | 9,16  | 1          |
| ausente    | 5193  | 8,6  | 0,00  | 0          |

**Leitura:** 91,4% dos dias são trabalhados, jornada média de 9,16h. Note que o status `parcial` (previsto no model) não apareceu — na base atual ninguém teve ausência + batidas no mesmo dia. Isso é um sanity check: a lógica de ausência e ponto não se sobrepõe, como esperado.

### 2. Absenteísmo por departamento

```sql
SELECT d.nome_departamento AS depto,
       COUNT(*) AS dias_total,
       SUM(CASE WHEN j.teve_ausencia THEN 1 ELSE 0 END) AS dias_ausente,
       ROUND(100.0*SUM(CASE WHEN j.teve_ausencia THEN 1 ELSE 0 END)/COUNT(*),2) AS taxa_absenteismo,
       ROUND(AVG(j.horas_trabalhadas),2) AS h_med
FROM {{ ref('fct_jornada_diaria') }} j
JOIN {{ ref('dim_departamento') }} d ON j.sk_departamento = d.sk_departamento
GROUP BY depto ORDER BY taxa_absenteismo DESC
```

| depto              | dias_total | dias_ausente | taxa_absenteismo | h_med |
|--------------------|-----------|--------------|------------------|-------|
| Enfermagem         | 10795     | 1277         | 11,83            | 10,17 |
| Tecnico_Apoio      | 14511     | 1325         | 9,13             | 9,44  |
| Assistencial       | 7951      | 710          | 8,93             | 7,24  |
| Engenharia_Clinica | 2778      | 238          | 8,57             | 7,27  |
| Faturamento        | 3741      | 281          | 7,51             | 7,38  |
| TI                 | 2322      | 161          | 6,93             | 7,43  |
| Suprimentos        | 4586      | 312          | 6,80             | 7,40  |
| Administrativo     | 6966      | 465          | 6,68             | 7,45  |
| Hotelaria          | 4628      | 297          | 6,42             | 7,44  |
| Manutencao         | 2055      | 127          | 6,18             | 7,46  |

**Leitura:** os departamentos de turno (Enfermagem 12x36, Tecnico_Apoio/Assistencial 24x7) têm maior absenteísmo **e** maior jornada média — Enfermagem trabalha 10,17h/dia (plantões longos). Os admin (`admin_8h`) ficam concentrados em ~6-7,5% e ~7,4h. O padrão é coerente com a realidade hospitalar: quem faz plantão falta mais e trabalha mais por dia.

### 3. Composição das ausências

```sql
SELECT tipo_ausencia, COUNT(*) dias,
       ROUND(100.0*COUNT(*)/SUM(COUNT(*)) OVER(),1) pct
FROM {{ ref('fct_jornada_diaria') }}
WHERE teve_ausencia GROUP BY tipo_ausencia ORDER BY dias DESC
```

| tipo_ausencia | dias | pct  |
|---------------|------|------|
| ferias        | 3504 | 67,5 |
| falta         | 1126 | 21,7 |
| atestado      | 563  | 10,8 |

**Insight de mercado — o mais importante da exploração:** **férias é 67,5% das ausências**. Férias é ausência *planejada*. Em People Analytics de verdade, nunca se mistura férias com o indicador de absenteísmo — senão a taxa fica inflada e perde o significado. O absenteísmo que importa pra gestão é o **não-planejado**: falta + atestado.

Essa descoberta muda o design do dashboard: ele precisa separar **planejado vs não-planejado**, não só mostrar "taxa de ausência" agregada.

### 4. Tendência mensal (planejado vs não-planejado)

```sql
SELECT strftime(data,'%Y-%m') mes,
       ROUND(100.0*SUM(CASE WHEN tipo_ausencia IN ('falta','atestado') THEN 1 ELSE 0 END)/COUNT(*),2) abs_nao_plan,
       ROUND(100.0*SUM(CASE WHEN tipo_ausencia='ferias' THEN 1 ELSE 0 END)/COUNT(*),2) ferias_pct
FROM {{ ref('fct_jornada_diaria') }} GROUP BY mes ORDER BY mes
```

| mes     | abs_nao_plan | ferias_pct |
|---------|--------------|------------|
| 2025-11 | 2,76         | 5,32       |
| 2025-12 | 2,50         | 6,01       |
| 2026-01 | 2,66         | 6,23       |
| 2026-02 | 2,98         | 5,60       |
| 2026-03 | 2,86         | 6,16       |
| 2026-04 | 3,07         | 5,47       |

**Leitura:** o absenteísmo não-planejado fica estável entre **2,5% e 3,1%/mês** — dentro da faixa realista de mercado (tipicamente 1,5%–4%). O gerador sintético produziu um sinal plausível, sem picos artificiais. Isso valida que a base serve pra simular análises reais.

### 5. Eventos de saúde ocupacional / compliance

```sql
SELECT SUM(CASE WHEN eh_plantao_extra THEN 1 ELSE 0 END) plantao_extra,
       SUM(CASE WHEN eh_interjornada_curta THEN 1 ELSE 0 END) interjornada_curta,
       SUM(CASE WHEN minutos_atraso>0 THEN 1 ELSE 0 END) dias_com_atraso,
       ROUND(AVG(CASE WHEN minutos_atraso>0 THEN minutos_atraso END),1) atraso_med_quando_ha
FROM {{ ref('fct_jornada_diaria') }}
```

| plantao_extra | interjornada_curta | dias_com_atraso | atraso_med_quando_ha |
|---------------|--------------------|-----------------|----------------------|
| 167           | 207                | 5505            | 10                   |

**Leitura:** eventos raros mas relevantes. **Interjornada curta** (menos de 11h entre turnos) é risco trabalhista direto — a CLT exige 11h de descanso entre jornadas. **Plantão prolongado** liga saúde ocupacional. Atraso só ocorre em 5.505 de 55.140 dias trabalhados (~10%), com média de 10 min — ou seja, atraso não é um problema sistêmico nesta base.

## O que a exploração decidiu

Sem escrever uma linha de dashboard, já sabemos:

1. **O dashboard de absenteísmo é viável e rico** — `fct_jornada_diaria` tem tudo.
2. **Tem que separar planejado (férias) de não-planejado (falta/atestado)** — diferencial de prática de mercado.
3. **O corte por departamento conta uma história clara** (turno × absenteísmo × jornada).
4. **A tendência mensal é estável** — bom pra mostrar baseline, e qualquer pico futuro vira alerta.
5. **Existe um ângulo de compliance** (interjornada curta, plantão extra) que pode virar um painel próprio.

## Conceitos novos introduzidos

- **EDA (Exploratory Data Analysis)** — fase de inspeção exploratória dos dados antes de modelar visualizações ou métricas. Barata, iterativa, descartável.
- **Sanity check** — verificação rápida de que os dados são plausíveis (ex: status `parcial` ausente confirma que ponto e ausência não se sobrepõem).
- **Absenteísmo planejado vs não-planejado** — distinção padrão em People Analytics: férias/licenças (planejado) ≠ falta/atestado (não-planejado). O KPI de gestão é o segundo.
- **Interjornada** — intervalo de descanso entre duas jornadas. A CLT exige mínimo de 11h; violar é risco trabalhista.

## Próximo passo

Com a exploração feita, partimos pra construção. Ver [09 — Dashboard de absenteísmo](09-dashboard-absenteismo.md) (a vir).
