# 09 — Dashboard de absenteísmo: planejado vs não-planejado

> Construímos o primeiro dashboard da Fase 3. Duas decisões o definem: (1) ele consome de um **mart agregado** do dbt, não do fato cru; (2) ele separa absenteísmo **planejado (férias)** do **não-planejado (falta + atestado)** — a distinção que muda completamente a leitura dos dados.

## Decisão 1 — o dashboard lê de um mart agregado

No [08](08-explorando-a-gold-eda.md) exploramos o `fct_jornada_diaria` com queries ad-hoc. Poderíamos pegar os números dessas queries e colar direto no HTML (foi o que os dashboards anteriores fizeram). Em vez disso, criamos um model dbt no meio:

```
fct_jornada_diaria (fato, 60.333 linhas)
        │  agrega por mês × departamento
        ▼
agg_absenteismo_mensal_depto (mart, ~60 linhas)  ← o dashboard lê DAQUI
        │
        ▼
absenteismo_completo.html
```

**Por que um mart no meio?** Porque é a prática de mercado: **BI lê de agregados, não de fatos crus.** As razões:

- **Definição única da métrica.** "Taxa de absenteísmo não-planejado" é definida *uma vez*, no SQL do mart. Se três dashboards usarem a métrica, todos leem a mesma definição — não há risco de um calcular `(falta+atestado)/total` e outro esquecer o atestado.
- **Testado e documentado.** O mart tem `schema.yml` com testes (`not_null`, `accepted_range 0-100`, unicidade do grão). Se a lógica quebrar, o `dbt build` falha *antes* do dashboard mostrar número errado.
- **Performance.** O dashboard lê ~60 linhas em vez de varrer 60 mil. Trivial aqui, mas é o padrão que escala.
- **Reaproveitável.** O mesmo mart serve o dashboard, uma query ad-hoc, um export pra Excel ou um BI tool — todos com números idênticos.

### Onde o mart mora — camada `marts/analytics/`

Criamos uma subpasta nova:

```
models/marts/
├── core/        # dims e fatos — o modelo dimensional "verdade"
└── analytics/   # marts de relatório — agregados prontos pra consumo
    └── agg_absenteismo_mensal_depto.sql
```

**Por que separar `core` de `analytics`?** `core` é o star schema canônico (reutilizável por qualquer análise). `analytics` são recortes específicos pra consumo (um agregado serve um dashboard ou um relatório). Misturar os dois polui o modelo dimensional com tabelas de propósito único. A separação é convenção comum em projetos dbt maduros (também vista como `marts/<dominio>/` ou camada `reporting/`).

O prefixo `agg_` sinaliza "tabela agregada" — convenção de nomenclatura que deixa o tipo do model óbvio no lineage.

### O grão do mart: mês × departamento

```sql
GROUP BY ano_mes, sk_departamento, nome_departamento, grupo_departamento
```

Escolhemos o grão mais fino que ainda serve o dashboard. De `(mês, depto)` você **deriva** tanto o ranking por departamento (soma sobre os meses) quanto a tendência mensal (soma sobre os deptos). Se tivéssemos agregado direto por departamento, perderíamos a dimensão temporal e precisaríamos de um segundo mart. **Regra prática: agregue no grão mais fino que responde suas perguntas, e deixe o consumidor somar pra cima.**

## Decisão 2 — planejado vs não-planejado

Esta é a parte que importa pra quem vai *usar* o dashboard.

A exploração mostrou que **férias é 67,5% de todas as ausências**. Férias é ausência *planejada* — a empresa sabe com antecedência, é direito do funcionário, não é problema a resolver. Jogar férias no indicador de absenteísmo:

- **infla a taxa** (faz parecer que o problema é maior do que é);
- **distorce o ranking** (departamentos com mais férias parecem ter mais absenteísmo);
- **esconde o sinal real** (falta e atestado, que são o que a gestão pode agir).

Por isso o mart calcula três taxas separadas:

```sql
ROUND(100.0 * dias_ausentes      / dias_total, 2) AS taxa_absenteismo_total,
ROUND(100.0 * dias_nao_planejado / dias_total, 2) AS taxa_nao_planejado,  -- KPI de gestão
ROUND(100.0 * dias_ferias        / dias_total, 2) AS taxa_ferias
```

### O resultado: o ranking vira de cabeça pra baixo

| Departamento | Total (com férias) | Não-planejado | O que aconteceu |
|---|---|---|---|
| Enfermagem | **11,83%** | 2,80% | Liderava o total — mas era quase tudo férias (9,0%) |
| TI | 6,93% | **3,23%** | Baixo total, mas **o que mais falta sem planejar** |
| Tecnico_Apoio | 9,13% | 2,75% | Alto total puxado por férias |

**Olhar só o total levaria a gestão a investigar Enfermagem** — quando o departamento que de fato mais falta de forma não-planejada é **TI**. Esse é o tipo de erro caro que a separação evita, e é o motivo de a distinção ser padrão em People Analytics.

## O dashboard em si

Página auto-contida (HTML + Chart.js via CDN), em [docs/analises/absenteismo_completo.html](../analises/absenteismo_completo.html). Quatro visualizações, cada uma com um propósito:

| Gráfico | Tipo | Pergunta que responde |
|---|---|---|
| Ranking total vs não-planejado | barras agrupadas | "Onde está o absenteísmo real, sem o ruído de férias?" |
| Tendência mensal | linhas (2 séries) | "O não-planejado está estável ou subindo?" |
| Composição das ausências | doughnut | "Quanto do total é planejado?" |
| Horas por dia trabalhado | barras horizontais | "Quem tem jornada mais pesada?" |

A escolha do **gráfico de barras agrupadas** pro ranking não é estética: colocar total e não-planejado lado a lado *no mesmo eixo* é o que torna a distorção das férias visível de relance. A mensagem do dashboard está na diferença entre as duas barras.

## Conceitos novos introduzidos

- **Mart agregado / reporting mart** — model dbt que pré-agrega dados pra consumo direto por BI/dashboard. BI lê daqui, não do fato cru.
- **Camada `analytics` / `reporting`** — separação dos marts de consumo dos dims/fatos `core`. Mantém o modelo dimensional limpo.
- **Grão de agregação** — o nível de detalhe de um mart agregado. Escolha o mais fino que responde suas perguntas; o consumidor soma pra cima.
- **Convenção de prefixo (`agg_`, `dim_`, `fct_`)** — o nome do model declara seu papel no lineage.

## Próximo passo

O dashboard atual é estático: os números estão embutidos no HTML. O próximo nível é **interatividade** — filtrar por departamento, navegar entre páginas (ex: um painel dedicado a interjornada curta / compliance). Ver [10 — Dashboard interativo](10-dashboard-interativo.md) (a vir).
