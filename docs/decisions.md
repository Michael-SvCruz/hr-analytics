# Decisões de Projeto

> Log cronológico de decisões. Cada entrada: data + decisão + motivo.

---

## 2026-05-28 — Fase 3: análises e dashboards interativos sobre a Gold

- **EDA antes de visualizar** ([`08-explorando-a-gold-eda.md`](aprendizado/08-explorando-a-gold-eda.md)): exploramos `fct_jornada_diaria` com `dbt show --inline` antes de construir qualquer dashboard. Insight central: **férias domina as ausências (67,5%)** e é planejada — separar do não-planejado (falta+atestado, ~2,8%/mês) muda o ranking por departamento.
- **Camada `marts/analytics/`** criada pra separar marts de relatório dos dims/fatos `core`:
  - `agg_absenteismo_mensal_depto` — grão mês × departamento (relatório grosso). [`09`](aprendizado/09-dashboard-absenteismo.md).
  - `agg_absenteismo_diario` — grão dia × departamento × **cargo** (~7k linhas), fonte do dashboard interativo. [`10`](aprendizado/10-dashboard-interativo.md).
  - *Motivo do mart diário:* o mensal não tinha granularidade de dia nem cargo. **Um visual nunca é mais fino que o grão do dado** — filtro por dia e quebra por cargo exigiram o grão fino; agrega-se pra cima no client-side.
- **Decisão de ferramenta — HTML+JS, não Evidence.dev:** avaliamos e montamos o Evidence (BI nativo dbt+DuckDB), mas o visual padrão ficou aquém do tema escuro que já tínhamos e o controle de layout era trabalhoso. Optamos por **HTML + Chart.js gerado**, mantendo controle total do layout e zero dependências. Projeto Evidence (`reports/`) removido.
- **Gerador** [`scripts/gerar_dashboards.py`](../scripts/gerar_dashboards.py): lê a Gold, embute os dados como JSON e emite 2 páginas auto-contidas em `docs/analises/` (`absenteismo_interativo.html`, `interjornada_curta.html`). Reprodutível quando a Gold muda.
- **Interatividade (client-side):** filtro de departamento com **auto-switch depto→cargo** nos gráficos, filtro de calendário (dia/intervalo), busca, ordenação por cabeçalho, toggle de dimensão, botão reset, e **modal de detalhe** na interjornada (batidas do dia 1 e dia 2 + descanso). Padrão: função `render()` única lê todos os filtros do DOM.
- **Interjornada — semântica confirmada:** a flag `eh_interjornada_curta` fica no **dia 2** (jornada que começa <11h após a anterior). Reconstruímos o período real pelos timestamps; descanso ~8h. **Caso de borda:** 1 dos 207 eventos tem entrada esquecida (ruído sintético) → descanso tratado como "indisponível", não inventado.
- **Cor do gráfico de horas:** teal `#199eb3` (escolha do usuário).
- **`dbt build` total: 135+ tests** (agg mensal +11, agg diário +7).

## 2026-05-27 — Experimento prático de SCD2 documentado

- Lab guiado em [`docs/aprendizado/07-snapshot-scd2-experimento.md`](aprendizado/07-snapshot-scd2-experimento.md): força promoção da Agatha Machado (2976.06 → 4500.00) no CSV e rastreia o ciclo `snapshot → dim → fato`.
- Conceito separado em [`06-snapshot-scd2-conceito.md`](aprendizado/06-snapshot-scd2-conceito.md) (problema, mecanismo, estratégias check vs timestamp, limitações).
- *Motivo:* o usuário pediu material reproduzível pra solidificar SCD2 — primeiro contato dele com dbt. Conceito + experimento separados pra que cada documento seja autocontido (~10-15 min cada).

## 2026-05-27 — Camada Gold: star schema + SCD2 via snapshot

- **3 dimensões** (`dim_data`, `dim_departamento`, `dim_funcionario`) + **3 fatos** (`fct_ponto`, `fct_ausencia`, `fct_jornada_diaria`) materializados em `main_gold`.
- **SCD Type 2** em `dim_funcionario` via `snapshots/snap_funcionarios.sql` com estratégia `check` (sem `updated_at` na fonte).
- **Surrogate keys** via `dbt_utils.generate_surrogate_key` — SK de funcionário = hash(`id_funcionario`, `dbt_valid_from`); SK de departamento = hash(nome).
- **Bootstrap da janela temporal**: para a 1ª versão de cada funcionário, `scd_valid_from` é reescrito como `data_admissao` — assim eventos históricos (ponto/ausência) anteriores ao primeiro snapshot ainda casam no join temporal.
- **Join temporal** fato ↔ dim SCD2: `evento_data BETWEEN scd_valid_from AND COALESCE(scd_valid_to, '9999-12-31')`. Validado: 0 NULLs em 144k linhas de fato.
- **`data_key INT YYYYMMDD`** como FK natural para `dim_data` (legível, ordenável, evita joins desnecessários).
- **fct_jornada_diaria** consolida ponto + ausência em 1 linha por funcionário/dia; grão travado por `dbt_utils.unique_combination_of_columns(sk_funcionario, data)`.
- **`dbt build` total: 124 tests** (era 72 pré-Gold), todos passando.
- Detalhes didáticos em [`docs/aprendizado/05-camada-gold-dimensional.md`](aprendizado/05-camada-gold-dimensional.md).

## 2026-05-14 — Stack analítica: DuckDB + dbt

- **Escolhida** DuckDB + dbt-duckdb como stack analítica (vs. Postgres+dbt, DuckDB puro, ou Polars).
- *Motivo:* zero infra, dbt completo (refs/tests/lineage/docs), portável para Snowflake/Postgres no futuro, ideal para volume <1GB.
- Estrutura nova em `analytics/hr_analytics/` (projeto dbt) + `analytics/hr.duckdb` (banco).
- Padrão Medallion adotado: Bronze (sources em CSV via `external_location`) → Silver (staging views) → Gold (marts tables).
- Detalhes em `docs/aprendizado/01-stack-duckdb-dbt.md` e `03-setup-passo-a-passo.md`.

## 2026-05-14 — Camada Silver e Bronze documentadas + 72 tests

- **Silver** implementada com 3 staging models: `stg_funcionarios`, `stg_ponto`, `stg_ausencias`. Tipagem correta, observação decomposta em flags (`tem_atraso`, `eh_plantao_extra`, `eh_interjornada_curta`, `atraso_minutos`).
- **Bronze** enriquecida com documentação completa de colunas e tests (não só PKs como antes).
- 72 tests rodando: not_null, unique, accepted_values, relationships — entre Bronze e Silver.
- Renomeado `timestamp` (palavra reservada SQL) para `momento` no stg_ponto.

## 2026-05-14 — csvkit instalado via pipx (não no venv do projeto)

- **csvkit** adotado como utilitário CLI para inspeção visual de CSV (`csvlook`, `csvstat`, `csvcut`, `csvgrep`).
- **Conflito descoberto:** csvkit 2.2.0 puxa `agate>=1.13`, mas dbt-core 1.11.9 exige `agate<1.10`. Instalar csvkit no venv quebraria as dependências do dbt (mesmo que aparentemente continuasse rodando).
- **Decisão:** instalar csvkit via **pipx** (ambiente isolado, comando disponível globalmente).
  - `brew install pipx` (Python global do linuxbrew, PEP 668 bloqueia pip direto)
  - `pipx install csvkit` (cria venv próprio em `~/.local/share/pipx/venvs/csvkit/`)
  - Comandos viram disponíveis em `~/.local/bin/csv*`
- **Por que não no requirements.txt:** csvkit é CLI de uso interativo, não importado por nenhum script do projeto. Pipx é o padrão moderno pra CLIs Python.
- **Lição:** sempre que houver conflito de dependência entre uma ferramenta CLI e uma biblioteca usada nos scripts, isolar a CLI com pipx em vez de forçar versões incompatíveis no venv.

## 2026-05-14 — Armadilha de formatação de CSV (lição aprendida)

- **Sintoma:** tests `relationships` no Bronze falharam com 100% de mismatches entre `registros_ponto.id_funcionario` e `funcionarios.id_funcionario`.
- **Causa raiz:** os CSVs gerados haviam sido **reformatados por uma extensão do VSCode** (provavelmente Rainbow CSV ou Edit CSV). Características do formato corrompido:
  - Delimitador virou `, ` (vírgula + espaço) em vez de `,`
  - Colunas pretty-printed com whitespace de alinhamento
  - Line endings CRLF
- **Por que enganou no Silver:** os models Silver fazem `TRIM()` nas colunas string, então o whitespace sumia antes do JOIN. No Bronze, sem TRIM, o JOIN falhava.
- **Fix imediato:** regenerar os 3 CSVs via `python scripts/gerar_*.py`. `csv.DictWriter` produz CSV limpo (sem padding, sem espaço após vírgula).
- **Lição:** **nunca abrir CSVs gerados em editores com auto-format.** Se precisar inspecionar, usar `head`, `column -t -s,`, ou DuckDB direto.
- **Mitigação futura:** considerar adicionar uma validação no início dos scripts geradores que rejeita CSVs com prefixo `, ` no header.

---

## 2026-05-12 — Inicialização

- **Repo independente** em `~/repos/hr-analytics`, fora do `agentspec`.
  - *Motivo:* manter framework e projeto separados; AgentSpec usado como plugin global.
- **Nome:** `hr-analytics` (padrão de mercado, inglês curto).
- **Stack:** indefinida — começamos com Faker e decidimos depois.
- **Primeiro agente:** `faker-specialist` (criado no AgentSpec) para gerar bases sintéticas.

## 2026-05-12 — Escopo inicial

- Duas bases:
  1. **Contratações** — cadastro de funcionários.
  2. **Registros de ponto** — batidas diárias.
- Bases adicionais e perguntas analíticas virão ao longo do projeto.

---

## 2026-05-13 — Piloto de registros de ponto (Engenharia Clínica)

**Contexto:** segunda base prevista no escopo. Decidimos validar com piloto antes da base completa, espelhando a estratégia da base de funcionários.

### Período

- **2025-11-01 → 2026-04-30** (6 meses corridos, 182 dias). Termina em dia "fechado" para análise.

### Modelo de jornada (piloto)

- **Administrativo (topo + meio)**: 8h seg-sex com 4 batidas (08:00, 12:00, 13:00, 17:00).
- **Operacional (base)**: turnos fixos manhã (06-14) / tarde (14-22) / noite (22-06), cobertura 24x7 com 2 batidas.
- **FDS** com escala reduzida (~50% trabalha).
- **Distribuição round-robin** de turnos.

### Ruídos injetados

| Tipo | Probabilidade | Como aparece |
|---|---|---|
| Atraso (5-15 min) | ~10% | Observação na batida de entrada |
| Falta sem aviso | ~2% | Linha em `ausencias.csv` |
| Atestado | ~1% | Linha em `ausencias.csv` |
| Férias (30d em bloco) | 1 funcionário/mês | Linhas em `ausencias.csv` |
| Esquecimento de batida | ~0.5% | Batida omitida |
| Plantão prolongado (8-13 dias seguidos) | ~3% | Observação `plantao_extra` + extensão de streak |
| Interjornada curta (5-9h) | ~2% | Observação `interjornada_curta` + troca de turno |

### Regra de descanso semanal

- Após **6 dias seguidos** trabalhados, força folga obrigatória — exceto ruído raro de plantão prolongado (8-13 dias).
- *Motivo:* sem essa regra, streaks viraram 15-27 dias (impossível na CLT). Com a regra, max=11, média=6.4.

### Estrutura de saída

- **Duas tabelas** por piloto: `registros_ponto_eng_clinica.csv` (batidas) + `ausencias_eng_clinica.csv` (falta/atestado/férias).
- *Motivo:* normalização — ausência não tem batida, então separar evita coluna nullable e facilita análise.

### Decisão de formato (CSV vs JSON vs Parquet)

- **Mantemos CSV** pra todo o piloto e base sintética.
- *Motivos:* dados planos sem aninhamento, volume pequeno (<25MB total), git-diffable, LLM-friendly, leitura direta em DuckDB/Polars/Pandas.
- **Parquet fica pra depois** — quando definirmos stack analítica ou volume crescer.
- **JSON não faz sentido aqui** — só inflaria sem benefício.

### Análise visual

- Criado dashboard HTML auto-contido em [`docs/analises/registros_ponto_piloto.html`](analises/registros_ponto_piloto.html).
- **Stack:** Chart.js 4 via CDN, dark theme, dados embutidos (hard-coded para piloto).
- *Decisão:* deixar estático mesmo — evolução pra geração dinâmica fica pra quando for base completa em produção.

---

## 2026-05-13 — Ajuste de quantidades em Tecnico_Apoio

Antes de gerar a base completa de ponto, decidimos ajustar a composição de Tecnico_Apoio pra refletir melhor a realidade hospitalar:

| Cargo | Antes | Alvo | Veio |
|---|---:|---:|---:|
| Técnico de Enfermagem | 66 | 95 | 99 |
| Técnico de Laboratório | 21 | 15 | 15 |
| Técnico de Farmácia | 12 | (mantém) | 12 |
| Auxiliar de Farmácia | 7 | (mantém) | 11 |

**Implementação:** ajustamos pesos em `gerar_funcionarios.py` (peso Téc Enf 75→120, peso Téc Lab 20→19) e aumentamos `k` de 573 → 617 em `random.choices` para acomodar o crescimento.

**Aceitamos variação estocástica de ±5 funcionários** — não vale refatorar pra alocação determinística nesta fase.

**Impacto:** base completa agora tem **644 funcionários** (era 600), com 507 ativos (era 454).

---

## 2026-05-13 — Ritmos de jornada por departamento (base completa)

Definimos um **ritmo** para cada departamento, com override por cargo onde fizer sentido. Implementado em `scripts/gerar_registros_ponto.py`.

### Ritmos disponíveis

| Ritmo | Descrição | Turnos | Quem |
|---|---|---|---|
| `admin_8h` | 8h seg-sex, 4 batidas | administrativo | Administrativo, Faturamento, TI + **todo topo/meio** |
| `diurno_2t` | 2 turnos diurnos seg-dom | manhã (06-14), tarde (14-22) | Hotelaria |
| `rev_24x7` | 3 turnos cobrindo 24x7 | manhã / tarde / noite (22-06) | Suprimentos, Manutenção, Assistencial, Eng. Clínica, Tec_Apoio (exceto Téc Enf) |
| `rev_12x36` | Escala CLT clássica hospitalar | diurno (07-19), noturno (19-07) — 1 dia on / 1 off | Enfermagem + **Téc de Enfermagem** (override) |

### Regras transversais

- **Topo + meio** (gestão) sempre `admin_8h`, independente do departamento.
- **Tecnico_Apoio**: gestão herdada de **Enfermagem** (`dept_chefia="Enfermagem"`). Téc de Enfermagem (62% do depto) segue ritmo da Enfermagem (12x36); demais cargos (Lab, Farm, Aux Farm) ficam em 24x7.
- **Noite menor em 24x7**: distribuição manhã:tarde:noite = 2:2:1 (noturno = 50% dos outros).
- **Noturno menor em 12x36**: distribuição diurno:noturno = 2:1 (mesma lógica: noturno = 50% do diurno).
- **TI**: sem on-call no FDS no piloto inicial. Reconsiderar se aparecer demanda analítica.

### Decisão estrutural — 12x36

- Modelado como **escala 1 dia on / 1 dia off** com dois grupos (A e B) alternando por paridade da data ordinal.
- *Por quê:* aproximação simples e determinística do padrão real (~15 dias/mês trabalhados).
- *Trade-off conhecido:* 12x36 real tem ciclo mais complexo (folga 36h cruzando dias). A simplificação aceita perda de realismo no espaçamento exato entre jornadas pra ganhar legibilidade no código.

### Férias na base completa

- **5% dos ativos** entram em férias (bloco 30d) a cada mês.
- Resultado: ~26% dos funcionários tiveram férias no período de 6 meses (coerente com rotação anual CLT — 30 dias/ano por funcionário).

### Schema de saída (base completa)

Adicionamos colunas `departamento`, `cargo` e `ritmo` em `registros_ponto.csv` (denormalização proposital pra facilitar análise sem joins).

### Resultado da geração

- **494 funcionários elegíveis** (ativos com admissão ≤ 2025-11-01).
- **139.257 batidas** (23 MB) + **5.193 ausências** (536 KB).
- Validações OK: nenhuma FK órfã, nenhum conflito batida+ausência no mesmo dia.

---

## Convenções acumuladas até aqui

- **Sintéticos planos**: CSV continua sendo o formato padrão até stack analítica ser definida.
- **Schema de saída denormalizado** quando facilita análise (não somos rigorosos com 3NF nos sintéticos).
- **Seed = 42** em todo gerador, sempre no topo do arquivo, `random.seed()` + `Faker.seed()`.
- **Validações via assert** ao final de cada script (FK, conflitos, contagens esperadas).
- **Variação estocástica de ±5%** aceita em alvos de contagem; refatorar pra alocação determinística só se virar bloqueio.
- **Helpers duplicados entre scripts** quando aumentam independência — decisão consciente.

---

## 2026-06-18 — Camada semântica (MetricFlow)

**Decisão:** introduzir a camada semântica do dbt (MetricFlow) sobre a Gold, em `models/semantic/`.

- 3 semantic models: `jornada_diaria` (sobre `fct_jornada_diaria`), `funcionario`, `departamento`.
- 13 metrics: `simple` (contagens/somas), `ratio` (taxas), `derived` (percentual do KPI).
- `dim_data` declarada como **time spine** (`time_spine.standard_granularity_column: data`) — pré-requisito do MetricFlow para `metric_time`.
- Ferramenta de consulta: `dbt-metricflow==0.13.0` (pinado em `requirements.txt`), CLI `mf`. Profile local → usar `DBT_PROFILES_DIR=.`.
- `mf validate-configs` 100% verde contra o banco; `dbt build` segue 142 PASS.

**Por quê:** a definição de "absenteísmo não-planejado" estava duplicada em 3 lugares (2 marts + JS do dashboard). A camada semântica centraliza o cálculo numa measure única — números consistentes em qualquer recorte. Convive com os marts `agg_*` (que seguem como fonte pré-agregada dos dashboards estáticos).

**Validação cruzada:** KPI por depto via `mf query` põe TI no topo (3,23%), igual ao dashboard; `headcount` ativo = 507, igual à base.

### Achado importante — jornada não tem sinal de sobrecarga

Antes de escolher a camada semântica, avaliamos uma análise de "jornada/horas extras por depto". **Descartada:** a distribuição de `horas_trabalhadas` é **bimodal por design** (≈8h administrativos / ≈12h plantonistas), sem cauda de hora extra; `minutos_atraso` é ruído uniforme (~1 min). Não há sobrecarga a minerar sem antes enriquecer o **gerador** (Fase 0) com variação real de jornada. Princípio: não inventar narrativa que o dado sintético não sustenta.
