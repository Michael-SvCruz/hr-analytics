# 03 — Setup passo-a-passo do projeto dbt + DuckDB

> Registro detalhado de **tudo que foi feito** para subir o projeto dbt neste repo, em 2026-05-14. Use isto para entender a estrutura, ou pra reconstruir do zero se algo der errado.

## Resumo

Em ~10 minutos, o projeto saiu disso:

```
hr-analytics/
├── scripts/        # gerador de dados
└── data/generated/ # CSVs
```

Pra isso:

```
hr-analytics/
├── scripts/        # gerador de dados (inalterado)
├── data/generated/ # CSVs (inalterados)
└── analytics/
    ├── hr.duckdb               # banco DuckDB (gerado, ignorado pelo git)
    └── hr_analytics/           # projeto dbt
        ├── dbt_project.yml     # config do projeto
        ├── profiles.yml        # config de conexão (local, versionado)
        ├── models/
        │   ├── staging/        # camada Silver (vazio ainda)
        │   │   └── sources.yml # camada Bronze (declarada aqui)
        │   └── marts/core/     # camada Gold (vazio ainda)
        ├── tests/
        ├── snapshots/
        ├── macros/
        └── seeds/
```

E rodando `dbt run` funciona — leu os 3 CSVs, contou 644 + 139257 + 5193 linhas.

## Passo a passo

### Passo 1 — Instalar dependências

```bash
cd ~/repos/hr-analytics
source .venv/bin/activate
pip install duckdb dbt-duckdb
```

**O que isso instala:**
- `duckdb` (1.5.2) — a engine analítica
- `dbt-duckdb` (1.10.1) — adapter
- `dbt-core` (1.11.9) — instalado como dependência transitiva

Vimos no output muitas dependências menores: `jinja2`, `pyyaml`, `agate`, `mashumaro`, etc. — todas trazidas automaticamente pelo dbt.

Atualizamos o `requirements.txt` **com versões pinadas** (boa prática de mercado):

```text
faker==40.15.0
duckdb==1.5.2
dbt-duckdb==1.10.1
```

**Por que pinar versões?**

- **Reprodutibilidade**: qualquer pessoa (ou o "você do futuro") que clonar o repo e rodar `pip install -r requirements.txt` vai instalar **exatamente** as mesmas versões. Sem surpresas tipo "antes funcionava, agora quebrou".
- **Controle de upgrades**: você decide *quando* atualizar e testa o impacto. Atualizações silenciosas em produção são uma fonte clássica de bug.
- **Padrão de mercado**: praticamente todo projeto profissional faz isso. Variações comuns: `requirements.txt` com pin exato, `pyproject.toml` + Poetry/uv, ou `Pipfile.lock`. Conceito é o mesmo.

**Como descobrir as versões:** após instalar, rodamos:

```bash
pip show faker duckdb dbt-duckdb | grep -E "^(Name|Version)"
```

E copiamos pro `requirements.txt` no formato `pacote==versao`.

**Como atualizar uma versão depois:**

```bash
pip install --upgrade duckdb
pip show duckdb | grep Version
# atualizar manualmente no requirements.txt
```

**Variações que você vai ver:**

- `==1.10.1` — pin exato (mais estrito, mais seguro)
- `~=1.10` — qualquer 1.10.x (aceita patches, recusa minors)
- `>=1.10,<2.0` — range explícito
- `^1.10.1` (Poetry) — equivale a `>=1.10.1,<2.0.0` (semver-compatível)

**Para nosso projeto:** ficamos com pin exato (`==`) — é o padrão mais conservador e o que recomendo até você ter experiência pra avaliar trade-offs de versionamento.

### Passo 2 — Inicializar o projeto dbt

```bash
mkdir -p analytics
cd analytics
dbt init hr_analytics --skip-profile-setup
```

O comando `dbt init` cria a estrutura padrão de um projeto dbt. Usamos `--skip-profile-setup` porque vamos criar o `profiles.yml` manualmente (local ao repo, não em `~/.dbt/`).

**Estrutura gerada:**

```
analytics/hr_analytics/
├── analyses/       # SQL exploratório (não rodado em prod)
├── macros/         # funções reusáveis em Jinja
├── models/
│   └── example/    # 2 models de exemplo (vamos remover)
├── seeds/          # CSVs versionados a serem carregados como tabelas
├── snapshots/      # SCD type 2 (versionar mudanças em dimensões)
├── tests/          # testes customizados em SQL
├── dbt_project.yml # config principal do projeto
└── README.md       # gerado pelo dbt (não importa)
```

### Passo 3 — Limpar exemplos e criar estrutura Medallion

```bash
rm -rf models/example
mkdir -p models/staging models/marts/core
```

**Por que essa estrutura?** Reflete o que combinamos no doc 02: `staging/` = Silver, `marts/core/` = Gold dimensional. Bronze fica declarado como **source** dentro de `staging/sources.yml`.

### Passo 4 — Configurar `dbt_project.yml`

Editamos pra refletir a estrutura Medallion:

```yaml
models:
  hr_analytics:
    staging:
      +materialized: view
      +schema: silver
    marts:
      +materialized: table
      +schema: gold
```

**Decisões:**
- `staging` como **view**: como Silver é só limpeza/tipagem leve, não vale persistir — view recomputa on-the-fly, sempre sincronizado com a fonte
- `marts` como **table**: queries de análise precisam ser rápidas, então materializamos como tabela física
- `+schema: silver` / `+schema: gold`: o dbt cria schemas separados no DuckDB (`main_silver`, `main_gold`), facilitando organização

### Passo 5 — Criar `profiles.yml` local

Por padrão dbt procura em `~/.dbt/profiles.yml`. Pra ter um projeto **portável e versionado**, colocamos no próprio repo:

```yaml
# analytics/hr_analytics/profiles.yml
hr_analytics:
  target: dev
  outputs:
    dev:
      type: duckdb
      path: '../hr.duckdb'
      schema: main
      threads: 4
```

**Pontos importantes:**
- `path: '../hr.duckdb'` — relativo ao diretório do dbt; o banco fica em `analytics/hr.duckdb`
- `threads: 4` — paralelismo na execução dos models
- Pra usar este arquivo, sempre rodamos com `--profiles-dir .`

### Passo 6 — Validar conexão

```bash
cd analytics/hr_analytics
dbt debug --profiles-dir .
```

Esperado:

```
Registered adapter: duckdb=1.10.1
Connection test: [OK connection ok]
All checks passed!
```

### Passo 7 — Declarar sources (camada Bronze)

Criamos `models/staging/sources.yml`:

```yaml
version: 2

sources:
  - name: raw
    description: "CSVs gerados pelos scripts. Camada Bronze."
    tables:
      - name: funcionarios
        meta:
          external_location: "../../data/generated/funcionarios.csv"
        # ... colunas

      - name: registros_ponto
        meta:
          external_location: "../../data/generated/registros_ponto.csv"

      - name: ausencias
        meta:
          external_location: "../../data/generated/ausencias.csv"
```

**Conceitos importantes aqui:**

1. **`sources`** é como o dbt registra dados que vêm "de fora" do projeto (geralmente outras tabelas no warehouse). Aqui usamos pra apontar pros CSVs.

2. **`external_location`** é uma feature do `dbt-duckdb`: diz "leia este arquivo como se fosse uma tabela". O DuckDB faz isso eficientemente — sem cópia, lê on-the-fly.

3. Daqui em diante, qualquer model que precisar dos dados crus referencia assim:

```sql
SELECT * FROM {{ source('raw', 'funcionarios') }}
```

Esse `{{ source(...) }}` é **Jinja templating** — o dbt substitui no momento da execução pela tabela/arquivo correto.

### Passo 8 — Smoke test

Criei temporariamente um model `_smoke_test.sql` que apenas conta linhas:

```sql
SELECT 'funcionarios' AS tabela, COUNT(*) AS n FROM {{ source('raw', 'funcionarios') }}
UNION ALL
SELECT 'registros_ponto', COUNT(*) FROM {{ source('raw', 'registros_ponto') }}
UNION ALL
SELECT 'ausencias',       COUNT(*) FROM {{ source('raw', 'ausencias') }}
```

Rodei com `dbt run --profiles-dir . --select _smoke_test` e validei via `dbt show`:

```
| tabela          |      n |
| --------------- | ------ |
| ausencias       |   5193 |
| funcionarios    |    644 |
| registros_ponto | 139257 |
```

**Bate** com o que sabemos da base. Depois removi o smoke test — não precisamos persistir essa view.

### Passo 9 — Atualizar `.gitignore`

Adicionamos no `.gitignore` do projeto:

```
analytics/**/target/        # output da compilação (regenerável)
analytics/**/dbt_packages/  # pacotes dbt instalados
analytics/**/logs/          # logs de execução
analytics/*.duckdb          # o banco (regenerável)
analytics/*.duckdb.wal      # write-ahead log do DuckDB
```

**Por quê:** todo arquivo gerado por `dbt run` é regenerável. O que importa é o **código** (yaml, sql) — esse vai pro git.

## Como rodar daqui em diante

Padrão de comandos:

```bash
# Sempre ativar o venv primeiro
cd ~/repos/hr-analytics
source .venv/bin/activate

# Entrar no diretório do projeto dbt
cd analytics/hr_analytics

# Executar comandos com --profiles-dir .
dbt debug --profiles-dir .                     # valida config
dbt run --profiles-dir .                       # roda todos os models
dbt run --profiles-dir . --select stg_*        # roda só os staging
dbt test --profiles-dir .                      # roda os tests
dbt docs generate --profiles-dir .             # gera docs HTML
dbt docs serve --profiles-dir .                # abre docs em http://localhost:8080
```

**Atalho útil:** podemos criar um `Makefile` ou alias depois para simplificar.

## Coisas pra reparar (e que vamos explorar)

- O comando `dbt show --inline "..."` permite testar queries sem criar arquivo
- `target/` contém o SQL **compilado** (Jinja já resolvido) — útil pra debug
- `dbt docs serve` gera um site navegável com lineage entre models
- `dbt run --select tag:silver` permite filtrar por tags
- Modificações em `profiles.yml` ou `dbt_project.yml` não precisam de reload — dbt relê a cada execução

## Estado neste momento

✅ Projeto dbt operacional, conectado ao DuckDB
✅ Sources declarados (Bronze)
⏳ Modelos staging (Silver) — próximo passo
⏳ Modelos marts (Gold)

Próximo doc: [04-sources-staging.md](04-sources-staging.md) — criar os primeiros `stg_*` models.
