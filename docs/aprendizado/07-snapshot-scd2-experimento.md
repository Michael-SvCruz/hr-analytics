# 07 — Experimento: SCD2 em ação

> Lab guiado, reproduzível em ~10 minutos. Você vai forçar uma "promoção" no CSV, rodar o snapshot, e ver o dbt criar uma versão nova **na sua frente**. Cada passo tem comando, saída esperada e o "por que isso importa".

## Pré-requisitos

- Camada Gold já materializada (`dbt build` rodado pelo menos uma vez — veja [05](05-camada-gold-dimensional.md)).
- Venv ativo: `source ~/repos/hr-analytics/.venv/bin/activate`.
- Estar no diretório do projeto dbt: `cd ~/repos/hr-analytics/analytics/hr_analytics`.

> O experimento abaixo foi escrito com a **Agatha Machado** como cobaia (primeiro funcionário ativo de nível base por ordem alfabética). Se você quiser usar outro funcionário, ajuste o `id_funcionario` em todos os blocos.

## Cenário

Vamos simular que a **Agatha Machado** (Técnico de Enfermagem) foi promovida e seu salário subiu de **2976.06 → 4500.00**. O objetivo é ver:

1. O snapshot capturando a mudança como uma versão nova.
2. `dim_funcionario` ganhando 2 linhas em vez de 1.
3. As batidas históricas continuando ligadas à versão antiga (preservando o histórico).

## Passo 1 — Escolher e identificar a cobaia

```bash
python3 -c "
import duckdb
con = duckdb.connect('../hr.duckdb', read_only=True)
rows = con.execute('''
  SELECT id_funcionario, nome, sobrenome, departamento, cargo, salario
  FROM main_silver.stg_funcionarios
  WHERE situacao = \'ativo\' AND nivel = \'base\'
  ORDER BY nome
  LIMIT 5
''').fetchall()
for r in rows:
    print(r)
"
```

**Saída esperada (primeira linha):**
```
('6d24f6dc-187a-464c-bcaf-8b31894d61cc', 'Agatha', 'Machado', 'Tecnico_Apoio', 'Técnico de Enfermagem', Decimal('2976.06'))
```

Guarda esse `id_funcionario` — vai aparecer várias vezes daqui pra frente.

## Passo 2 — Tirar o "antes" no snapshot

```bash
python3 -c "
import duckdb
con = duckdb.connect('../hr.duckdb', read_only=True)
rows = con.execute('''
  SELECT id_funcionario, cargo, salario, dbt_valid_from, dbt_valid_to
  FROM snapshots.snap_funcionarios
  WHERE id_funcionario = \'6d24f6dc-187a-464c-bcaf-8b31894d61cc\'
  ORDER BY dbt_valid_from
''').fetchall()
for r in rows:
    print(r)
print('Total de linhas:', len(rows))
"
```

**Esperado:** 1 linha, com `dbt_valid_to = None` (versão atual aberta).

> **Por que isso importa:** baseline. Tudo que vier a seguir comparamos com esse estado.

## Passo 3 — Forçar a mudança no CSV

```bash
python3 << 'EOF'
import csv

CSV_PATH = '../../data/generated/funcionarios.csv'
TARGET_ID = '6d24f6dc-187a-464c-bcaf-8b31894d61cc'
NOVO_SALARIO = '4500.00'

with open(CSV_PATH, newline='', encoding='utf-8') as f:
    reader = csv.reader(f)
    header = next(reader)
    rows = list(reader)

idx_id = header.index('id_funcionario')
idx_sal = header.index('salario')

alterados = 0
for r in rows:
    if r[idx_id] == TARGET_ID:
        print(f'Antes:  {r[idx_id]}  salario={r[idx_sal]}')
        r[idx_sal] = NOVO_SALARIO
        print(f'Depois: {r[idx_id]}  salario={r[idx_sal]}')
        alterados += 1

with open(CSV_PATH, 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerow(header)
    w.writerows(rows)

print(f'Linhas alteradas: {alterados}')
EOF
```

**Esperado:** "Linhas alteradas: 1" e a transição `2976.06 → 4500.00` impressa.

> **Por que isso importa:** estamos simulando o tipo de mudança que aconteceria na fonte de RH (ERP, planilha, sistema interno). O snapshot não sabe nada disso ainda.

## Passo 4 — Conferir que a Silver enxerga o novo valor

```bash
python3 -c "
import duckdb
con = duckdb.connect('../hr.duckdb', read_only=True)
rows = con.execute('''
  SELECT id_funcionario, cargo, salario
  FROM main_silver.stg_funcionarios
  WHERE id_funcionario = \'6d24f6dc-187a-464c-bcaf-8b31894d61cc\'
''').fetchall()
for r in rows:
    print(r)
"
```

**Esperado:** salário **4500.00**.

> **Por que isso importa:** `stg_funcionarios` é uma `view` — não persiste dados. Ela releu o CSV automaticamente, **sem `dbt run`**. Esse é o trade-off da materialização `view`: sempre fresca, ao custo de recomputar a cada query.

## Passo 5 — Disparar o snapshot

```bash
dbt snapshot
```

**Esperado:** `PASS=1`, log com `OK snapshotted snapshots.snap_funcionarios`.

> **Por que isso importa:** o `dbt snapshot` é o **único** mecanismo que vai comparar a fonte com o estado anterior e decidir o que versionar. Se você esquecer dele, o histórico nunca é capturado.

## Passo 6 — Conferir as 2 versões da Agatha no snapshot

```bash
python3 -c "
import duckdb
con = duckdb.connect('../hr.duckdb', read_only=True)
rows = con.execute('''
  SELECT id_funcionario, cargo, salario, dbt_valid_from, dbt_valid_to
  FROM snapshots.snap_funcionarios
  WHERE id_funcionario = \'6d24f6dc-187a-464c-bcaf-8b31894d61cc\'
  ORDER BY dbt_valid_from
''').fetchall()
for r in rows:
    print(r)
print('Total de linhas:', len(rows))
"
```

**Esperado:**
- **Linha 1** (versão antiga): `salario=2976.06`, `valid_to` agora preenchido com o timestamp atual.
- **Linha 2** (versão nova): `salario=4500.00`, `valid_from` igual ao `valid_to` da antiga, `valid_to=None`.
- **Total: 2 linhas**.

> **Por que isso importa:** o `valid_to` da versão antiga é **exatamente igual** ao `valid_from` da nova — o dbt costura as janelas pra que **não haja gap nem overlap**. Em qualquer ponto no tempo, **uma única versão** está vigente. Esse é o invariante central do SCD2.

## Passo 7 — Conferir o estado de `dim_funcionario` antes do rebuild

```bash
python3 -c "
import duckdb
con = duckdb.connect('../hr.duckdb', read_only=True)
rows = con.execute('''
  SELECT sk_funcionario, id_funcionario, cargo, salario,
         scd_valid_from, scd_valid_to, eh_versao_atual
  FROM main_gold.dim_funcionario
  WHERE id_funcionario = \'6d24f6dc-187a-464c-bcaf-8b31894d61cc\'
  ORDER BY scd_valid_from
''').fetchall()
for r in rows:
    print(r)
print('Total de versoes:', len(rows))
"
```

**Esperado:** ainda **1 linha**, com salário **2976.06** e `eh_versao_atual=True`.

> **Por que isso importa:** `dim_funcionario` é materializada como `table`. Ela tem o **snapshot do snapshot** — congelada no momento do último `dbt run`. Apesar do snapshot já estar atualizado, a dim ainda não sabe. Isso é o oposto da `view` da Silver no passo 4.

## Passo 8 — Rebuildar `dim_funcionario`

```bash
dbt run --select dim_funcionario
```

E depois conferir de novo:

```bash
python3 -c "
import duckdb
con = duckdb.connect('../hr.duckdb', read_only=True)
rows = con.execute('''
  SELECT sk_funcionario, id_funcionario, cargo, salario,
         scd_valid_from, scd_valid_to, eh_versao_atual
  FROM main_gold.dim_funcionario
  WHERE id_funcionario = \'6d24f6dc-187a-464c-bcaf-8b31894d61cc\'
  ORDER BY scd_valid_from
''').fetchall()
for r in rows:
    print(r)
print('Total de versoes:', len(rows))
"
```

**Esperado:** **2 linhas**:

| sk_funcionario | salario | scd_valid_from | scd_valid_to | eh_versao_atual |
|---|---|---|---|---|
| hash A | 2976.06 | 2024-02-02 (data de admissão) | timestamp do snapshot de agora | `False` |
| hash B (≠ A) | 4500.00 | timestamp do snapshot de agora | `None` | `True` |

> **Por que isso importa:**
> - **SKs diferentes** — cada versão é uma "entidade lógica" distinta no warehouse. Fatos antigos podem continuar apontando pra SK antiga sem ambiguidade.
> - **`scd_valid_from` da versão antiga é a `data_admissao` da Agatha**, não a data do snapshot inicial. Isso é o **bootstrap** que o `dim_funcionario.sql` faz — pega a primeira versão de cada id e reescreve seu `valid_from` pra cobrir todo o histórico.

## Passo 9 — Rebuildar os fatos e ver o efeito

```bash
dbt run --select fct_ponto fct_ausencia fct_jornada_diaria
```

Depois rodar:

```bash
python3 -c "
import duckdb
con = duckdb.connect('../hr.duckdb', read_only=True)
rows = con.execute('''
  SELECT
    fp.sk_funcionario,
    df.salario,
    df.eh_versao_atual,
    df.scd_valid_from,
    df.scd_valid_to,
    COUNT(*) AS qtd_batidas,
    MIN(fp.data_referencia) AS primeira,
    MAX(fp.data_referencia) AS ultima
  FROM main_gold.fct_ponto fp
  JOIN main_gold.dim_funcionario df USING (sk_funcionario)
  WHERE df.id_funcionario = \'6d24f6dc-187a-464c-bcaf-8b31894d61cc\'
  GROUP BY fp.sk_funcionario, df.salario, df.eh_versao_atual, df.scd_valid_from, df.scd_valid_to
  ORDER BY df.scd_valid_from
''').fetchall()
for r in rows:
    print(r)
"
```

**Esperado:** **1 linha**, apontando pra SK da versão **antiga** (2976.06), com `eh_versao_atual=False`, agrupando todas as ~170 batidas históricas.

> **Por que isso importa:**
> - **Todas as batidas continuam grudadas na versão antiga**. Relatórios sobre março de 2026 vão usar salário **2976.06**, não 4500.00. **A história foi preservada.**
> - **Zero batidas na versão nova** — porque o range das batidas (2025-11 a 2026-04) está totalmente dentro da janela de validade da versão antiga (2024-02 → momento do snapshot).
> - Se daqui a 6 meses chegarem batidas novas (datadas após o snapshot), elas vão cair automaticamente na SK nova. **Sem você precisar mexer em nada** — o `BETWEEN scd_valid_from AND scd_valid_to` no `fct_ponto.sql` resolve sozinho.

## O ciclo completo, em uma frase

```
CSV muda  →  dbt snapshot (versiona)  →  dbt run dim (lê histórico)
                                              ↓
                                     dbt run fct_* (join temporal escolhe SK certa)
```

Esses 4 passos são **conceitualmente independentes** — em produção você normalmente roda os 4 numa orquestração só (`dbt build`), mas dá pra ter snapshot em frequência alta (capturar mudanças logo) e fatos em frequência menor (custo de rebuild).

## Bônus — gerar uma 3ª versão

Quer ver mais uma vez? Reverte o CSV pro estado original:

```bash
python3 << 'EOF'
import csv
CSV_PATH = '../../data/generated/funcionarios.csv'
TARGET_ID = '6d24f6dc-187a-464c-bcaf-8b31894d61cc'
with open(CSV_PATH, newline='', encoding='utf-8') as f:
    reader = csv.reader(f); header = next(reader); rows = list(reader)
i_id, i_sal = header.index('id_funcionario'), header.index('salario')
for r in rows:
    if r[i_id] == TARGET_ID: r[i_sal] = '2976.06'
with open(CSV_PATH, 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f); w.writerow(header); w.writerows(rows)
print('Revertido.')
EOF
```

Roda `dbt snapshot` de novo. Agora o snapshot vai detectar **outra mudança** (4500 → 2976.06) e criar uma **3ª versão**. Cheque com o mesmo SELECT do Passo 6.

Repare que o dbt **não tenta "voltar" no tempo** — pra ele, voltar ao valor anterior é uma nova mudança, com sua própria janela. Snapshot é estritamente **append-only no histórico**.

## Limpeza (opcional)

Se quiser zerar tudo e voltar pro estado inicial pra repetir o experimento do zero:

```bash
# Mantém o CSV no estado original e apaga o banco — força tudo a ser reconstruído.
python3 << 'EOF'
import csv
CSV_PATH = '../../data/generated/funcionarios.csv'
TARGET_ID = '6d24f6dc-187a-464c-bcaf-8b31894d61cc'
with open(CSV_PATH, newline='', encoding='utf-8') as f:
    reader = csv.reader(f); header = next(reader); rows = list(reader)
i_id, i_sal = header.index('id_funcionario'), header.index('salario')
for r in rows:
    if r[i_id] == TARGET_ID: r[i_sal] = '2976.06'
with open(CSV_PATH, 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f); w.writerow(header); w.writerows(rows)
EOF

rm ../hr.duckdb
dbt build
```

> Note que apagar o banco apaga **todo o histórico do snapshot**. Em produção isso seria catastrófico — aqui é só um lab.

## O que você aprendeu na prática

- Snapshot **detecta** mudanças comparando o CSV atual com o estado anterior.
- Snapshot **versiona** preenchendo `valid_to` da linha antiga e abrindo uma nova.
- `dim_funcionario` **traduz** o snapshot pra colunas de negócio (`scd_valid_from`, `eh_versao_atual`) e gera **SK por versão**.
- O fato **junta** com a dim pelo intervalo temporal — cada evento "olha" pra versão certa.
- Materialização **importa**: `view` (Silver) acompanha a fonte automaticamente; `table` (Gold) precisa de `dbt run`.

Esse padrão — **fonte mutável + snapshot + dim SCD2 + fato com join temporal** — é o vocabulário comum de praticamente todo data warehouse de RH, financeiro, contratos, qualquer coisa que evolui no tempo.
