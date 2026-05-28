# 06 — Snapshot e SCD2 no dbt: conceito

> Por que `dbt snapshot` existe, o que ele faz por baixo dos panos, e por que ele é o único mecanismo do dbt que acumula estado entre execuções. Pré-requisito didático pra Camada Gold ter sentido.

## O problema que snapshot resolve

Imagine o CSV `funcionarios.csv`. Hoje o João tem:

```
id=42, cargo='Enfermeiro', salario=6000
```

Daqui a 3 meses ele é promovido — o CSV é regenerado e agora tem:

```
id=42, cargo='Gestor', salario=9000
```

**O CSV só conhece o estado atual. A história anterior sumiu.**

Isso é um problema sério em analytics:

- Relatório de "folha de pagamento por departamento em janeiro" — vai contar João como Gestor, mas em janeiro ele era Enfermeiro. **Errado.**
- "Quem foi promovido nos últimos 12 meses?" — impossível responder, não temos o "antes".
- "Salário médio de Enfermeiro ao longo do tempo" — quebrado, porque a definição de quem é "Enfermeiro" muda silenciosamente.

A fonte (CSV, tabela de OLTP, API de RH, planilha) é **mutável**. O data warehouse precisa de **histórico**. Snapshot é o mecanismo que dá histórico de graça.

## O que snapshot faz

Toda vez que você roda `dbt snapshot`, ele:

1. **Lê a tabela fonte** (no nosso projeto: `stg_funcionarios`).
2. **Compara linha a linha** (pela `unique_key`) com o que ele já tinha guardado da execução anterior.
3. **Se as colunas marcadas em `check_cols` mudaram**, faz duas coisas:
   - Na linha antiga, preenche `dbt_valid_to = agora` (fecha a janela de validade).
   - Insere uma linha nova com `dbt_valid_from = agora` e `dbt_valid_to = NULL` (versão atual aberta).
4. **Se nada mudou**, não faz nada. A linha continua aberta com `dbt_valid_to = NULL`.

O resultado é uma tabela que **cresce ao longo do tempo**, mantendo todas as versões pelas quais cada entidade passou. Ela nunca é regenerada do zero — só recebe novos appends e updates de `valid_to`.

## Exemplo concreto: a vida do João

**Execução 1 — 2026-05-19** (primeira vez rodando `dbt snapshot`, CSV original):

| id | nome | cargo | salario | dbt_valid_from | dbt_valid_to |
|----|------|-------|---------|----------------|--------------|
| 42 | João | Enfermeiro | 6000 | 2026-05-19 | `NULL` |

**Execução 2 — 2026-08-15** (CSV regenerado, João virou Gestor):

| id | nome | cargo | salario | dbt_valid_from | dbt_valid_to |
|----|------|-------|---------|----------------|--------------|
| 42 | João | Enfermeiro | 6000 | 2026-05-19 | **2026-08-15** |
| 42 | João | Gestor | 9000 | **2026-08-15** | `NULL` |

A primeira linha foi "fechada" automaticamente. Uma nova foi aberta. O João agora tem **2 versões** na tabela.

Qualquer consulta agora consegue dizer: "em julho de 2026, João era Enfermeiro com salário 6000" — basta filtrar pelo intervalo `dbt_valid_from <= '2026-07-15' < dbt_valid_to` (ou `dbt_valid_to IS NULL`).

**Execução 3 — 2026-08-15 (mesmo dia, sem mudança no CSV)**: nada acontece. O snapshot é idempotente — rodar várias vezes no mesmo estado não cria linhas duplicadas.

## As colunas mágicas que o dbt adiciona

Quando você olhar a tabela `snapshots.snap_funcionarios` no DuckDB, vai ver colunas **que não estão no SELECT do seu snapshot**:

- **`dbt_valid_from`** — quando essa versão começou a valer.
- **`dbt_valid_to`** — quando deixou de valer. `NULL` = versão atual (aberta).
- **`dbt_scd_id`** — hash único da versão (a "PK natural" do snapshot).
- **`dbt_updated_at`** — alias do `valid_from` (vestígio histórico do dbt).

O dbt **injeta isso automaticamente**. Essa é a mágica: você escreve um `SELECT * FROM stg_funcionarios` simples e ganha versionamento de graça.

## As duas estratégias: check vs timestamp

No bloco `config` do snapshot você escolhe uma das duas:

### `strategy='check'` (a que usamos)

```sql
{{ config(
    strategy='check',
    check_cols=['cargo', 'nivel', 'departamento', 'salario', 'situacao']
) }}
```

A cada run, o dbt compara o valor das colunas listadas em `check_cols` com o que ele já tinha. Se algum valor mudou, versiona.

**Quando usar:** a fonte **não tem** uma coluna confiável de `updated_at`. É o nosso caso — o CSV não carrega timestamp de última modificação.

**Trade-off:** mais caro computacionalmente (precisa comparar valores), mas mais robusto.

### `strategy='timestamp'`

```sql
{{ config(
    strategy='timestamp',
    updated_at='updated_at_col'
) }}
```

A cada run, o dbt confia numa coluna de timestamp da fonte. Se `updated_at` da fonte for maior que o `dbt_valid_from` da linha vigente, versiona.

**Quando usar:** a fonte mantém `updated_at` com disciplina (ex: tabela de OLTP com trigger que atualiza esse campo).

**Trade-off:** mais barato (só compara um timestamp), mas se a fonte mentir, o histórico mente junto.

## Onde snapshot vive (e como o dbt trata diferente)

Snapshot **não é um model**. Ele tem regras próprias:

| Aspecto | Models (`models/`) | Snapshots (`snapshots/`) |
|---|---|---|
| Pasta padrão | `models/` | `snapshots/` |
| Sintaxe | `SELECT ...` | `{% snapshot nome %}...{% endsnapshot %}` |
| Comando que dispara | `dbt run` | `dbt snapshot` |
| Materialização | view, table, incremental, ephemeral | sempre table, **sempre incremental por dentro** |
| Recria do zero? | sim (table) ou recomputa (view) | **nunca** — só faz append/update |
| Estado entre runs? | nenhum (idempotente) | **acumula histórico** |
| Schema típico | `main_silver`, `main_gold` | `snapshots` |

A ordem do `dbt build` é: **sources → seeds → snapshots → models → tests**. Snapshots rodam **antes** dos models pra que `dim_funcionario` já possa ler o histórico atualizado.

### Regra de ouro

Snapshot é **a única coisa no dbt que acumula estado entre execuções**. Se você apagar o `hr.duckdb`, **você perde todo o histórico** do snapshot — não dá pra reconstruir, porque a fonte original já foi sobrescrita.

Em produção:

- O banco onde vive o snapshot é versionado/backupado com cuidado redobrado.
- Snapshot roda em job dedicado, geralmente em frequência alta (a cada N minutos/horas), pra capturar mudanças logo.
- Nunca se rode `dbt snapshot` apontando pra fonte vazia ou incompleta — você pode "fechar" linhas erroneamente como se tivessem sumido.

## Como `dim_funcionario` consome o snapshot

Releia o nosso model:

```sql
WITH snap AS (
    SELECT * FROM {{ ref('snap_funcionarios') }}   -- referencia o snapshot
),
versionado AS (
    SELECT
        {{ dbt_utils.generate_surrogate_key(['id_funcionario', 'dbt_valid_from']) }} AS sk_funcionario,
        id_funcionario,
        ...
        CAST(dbt_valid_from AS TIMESTAMP) AS scd_valid_from,
        CAST(dbt_valid_to   AS TIMESTAMP) AS scd_valid_to,
        dbt_valid_to IS NULL              AS eh_versao_atual
    FROM snap
)
SELECT * FROM versionado
```

A dim **lê do snapshot** e:

1. **Renomeia** as colunas técnicas do dbt (`dbt_valid_from` → `scd_valid_from`, `dbt_valid_to` → `scd_valid_to`) pra nomes do nosso domínio, escondendo o "como" do dbt.
2. **Gera a SK do fato** como hash de `id_funcionario + dbt_valid_from`. Cada versão fica com SK diferente. Esse é o detalhe que faz o SCD2 funcionar — o fato aponta pra **uma SK específica**, que é uma **versão específica**, não pra um id genérico.
3. **Adiciona uma flag de conveniência** `eh_versao_atual` (que nada mais é que `dbt_valid_to IS NULL`).

O fato vai joinar com a dim pelo intervalo de validade — assunto da próxima documentação (07 — experimento).

## Limitações importantes

- **Snapshot não captura mudanças que aconteceram entre runs.** Se o João foi promovido 3 vezes no mesmo dia e o snapshot só roda à noite, você só vê a última versão. Solução: rodar com mais frequência, ou usar CDC real (Debezium, Fivetran) que captura cada evento.
- **Snapshot não detecta exclusões.** Se uma linha **sumir** da fonte, o snapshot **não fecha** a versão dela — ela continua aberta como se ainda existisse. Pra tratar isso, precisa do parâmetro `invalidate_hard_deletes=True` (não usamos aqui).
- **Schema da fonte não pode mudar livremente.** Se você adicionar uma coluna nova à fonte e ela estiver em `check_cols`, o dbt vai considerar que tudo mudou — porque a coluna antes era NULL.

## Por que snapshot é didaticamente especial

Praticamente tudo no dbt é **declarativo e stateless** — você escreve um SELECT, o dbt materializa, ponto. Roda de novo, materializa de novo, mesmo resultado.

Snapshot **quebra essa promessa**: ele é declarativo **na intenção** ("eu quero versionar essas colunas"), mas **stateful no efeito** (a tabela cresce e nunca se reseta).

É um caso interessante de design — o dbt protege essa "anomalia" com:

- Pasta separada (`snapshots/`).
- Comando separado (`dbt snapshot`).
- Sintaxe diferente (`{% snapshot %}` Jinja).

Esse cercado existe pra você, lendo o código, **saber imediatamente** que aquele arquivo tem comportamento especial e tratar com cuidado.

## Próximo passo

Você entende a teoria — agora ver acontecendo é o que solidifica. Vai pro **07 — Experimento: SCD2 em ação**, onde a gente força uma mudança no CSV e acompanha a versão nova nascendo.
