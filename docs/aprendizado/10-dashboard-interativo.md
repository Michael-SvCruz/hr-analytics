# 10 — Dashboard interativo: filtros, navegação e detalhe

> Evoluímos os dashboards estáticos para **interativos**: filtro por departamento, calendário (dia/intervalo), busca, ordenação, troca de dimensão e um pop-up de detalhe — tudo numa página HTML auto-contida, gerada por um script Python a partir da Gold. Sem servidor, sem framework de BI.

## A decisão: HTML+JS gerado, não uma ferramenta de BI

Antes de construir, avaliamos o **Evidence.dev** — ferramenta de BI feita pra stack dbt+DuckDB (você escreve SQL+Markdown e ela gera um site interativo). Chegamos a montar o projeto e funcionou, mas o visual padrão dela ficou aquém do tema escuro denso que já tínhamos nos dashboards anteriores, e o controle fino de layout era trabalhoso.

Decisão: **continuar com HTML + Chart.js**, agora com interatividade escrita à mão em JavaScript. Trade-off consciente:

| HTML+JS (escolhido) | Evidence.dev |
|---|---|
| Controle total do layout (o tema que já gostávamos) | Visual padronizado, custom CSS frágil |
| Zero dependências novas, página abre com duplo-clique | Toolchain Node, build step |
| Interatividade na mão (mais JS) | Filtros/multipage nativos |
| Dados embutidos na página | Lê o DuckDB direto |

Para um projeto de estudo onde o layout importa e queremos entender os fundamentos, HTML+JS venceu. Em um time grande com muitos dashboards, a balança penderia pro Evidence.

## O padrão: um gerador que lê a Gold e emite HTML

O coração é [scripts/gerar_dashboards.py](../../scripts/gerar_dashboards.py). Ele:

1. Conecta no DuckDB (`analytics/hr.duckdb`, somente leitura).
2. Consulta os marts/tabelas Gold.
3. Serializa os dados como **JSON embutido** no HTML (`const AGG = [...]`).
4. Escreve dois arquivos auto-contidos em `docs/analises/`.

```text
agg_absenteismo_diario  ─┐
fct_jornada_diaria       ├─→  gerar_dashboards.py  ─→  absenteismo_interativo.html
dim_funcionario          │                          └─→  interjornada_curta.html
dim_departamento        ─┘
```

**Por que um gerador em vez de escrever o HTML à mão?** Porque os números ficam embutidos no momento da geração — quando a Gold muda, basta rodar `python scripts/gerar_dashboards.py` de novo e os dashboards se atualizam. A página continua auto-contida (Chart.js via CDN), mas os dados nunca ficam desatualizados manualmente. É o meio-termo entre "dashboard estático com número colado" e "BI conectado ao vivo".

## O grão dos dados decide o que dá pra fazer

Aqui veio a lição mais importante. O painel de absenteísmo lia do mart **mensal × departamento** ([09](09-dashboard-absenteismo.md)). Quando quisemos:

- **filtrar por dia** (calendário), e
- **quebrar por cargo** ao selecionar um departamento,

…o mart mensal **não dava conta**: ele não tem granularidade diária nem a coluna `cargo`. A regra que vale lembrar:

> **Um visual nunca é mais fino que o grão do dado que o alimenta.** Para filtrar por dia, você precisa de dados por dia. Para quebrar por cargo, precisa de cargo no grão.

A solução foi criar um mart mais fino, `agg_absenteismo_diario` (grão **data × departamento × cargo**, ~7 mil linhas). De um grão fino você **agrega pra cima** (soma por mês, por departamento) no próprio JavaScript; o contrário é impossível. O mart mensal continua existindo pra relatórios mais grosseiros — ter os dois grãos é comum (camada de sumário + camada de detalhe).

## As interações (tudo client-side)

Com os dados embutidos, toda a interatividade é JavaScript puro sobre o array — nenhuma ida ao servidor.

### 1. Filtro de departamento + auto-switch para cargo

O `<select>` de departamento filtra o dash inteiro. O detalhe esperto: ao selecionar um departamento, os gráficos de ranking e de horas **trocam a dimensão automaticamente** de departamento para cargo:

```javascript
const dimKey = dept === '__all__' ? 'nome_departamento' : 'cargo';
```

Sem departamento → compara departamentos. Com um departamento → compara os cargos dentro dele. Títulos e textos de insight se ajustam sozinhos.

### 2. Filtro de calendário (dia ou intervalo)

Dois `<input type="date">` (De/Até). Como os dados são diários, o filtro é uma simples comparação de string (datas em `YYYY-MM-DD` ordenam lexicograficamente):

```javascript
(!de || r.data >= de) && (!ate || r.data <= ate)
```

Os campos vêm limitados ao período disponível (`min`/`max`), evitando escolher datas sem dados.

### 3. Botão "Limpar filtros"

Reseta tudo de uma vez (departamento, datas, busca, ordenação, dimensão) e re-renderiza. Pequeno, mas é o tipo de affordance que todo dashboard sério tem.

### 4. Tabela com ordenação por cabeçalho

Na página de interjornada, clicar no cabeçalho ordena (1º clique crescente, repetir alterna), com seta ▲/▼. Numérico (descanso) ordena como número e joga nulos pro fim; texto usa `localeCompare('pt-BR')`.

### 5. Toggle de dimensão

Botão segmentado "Departamento / Cargo" no gráfico de eventos, respeitando o filtro do topo.

### 6. Pop-up de detalhe (modal)

Clicar numa ocorrência de interjornada abre um modal com **as batidas dos dois dias** envolvidos: a saída da jornada anterior (dia 1) e a entrada que viola o descanso (dia 2), com o intervalo entre elas. Os dados de cada batida vêm pré-embutidos em cada registro (`b1`, `b2`). Fecha com X, clique fora ou Esc.

Isso exigiu reconstruir o intervalo de descanso pelos timestamps reais — e revelou um caso de **entrada esquecida** (ruído sintético) que tratamos como "indisponível" em vez de inventar um número. Ver [decisions.md](../decisions.md).

## Como `render()` amarra tudo

O padrão de toda a interatividade é uma única função `render()` que:

1. lê o estado atual de **todos** os filtros (do DOM);
2. filtra o array embutido;
3. recalcula KPIs, agrupa pros gráficos, ordena a tabela;
4. atualiza os gráficos existentes (`chart.update()`) em vez de recriá-los.

Cada controle (`<select>`, datas, busca, ordenação, toggle, reset) só faz uma coisa: mexer no estado e chamar `render()`. Isso mantém o comportamento consistente — qualquer combinação de filtros compõe corretamente, porque tudo passa pelo mesmo lugar.

## Conceitos novos introduzidos

- **Página auto-contida com dados embutidos** — HTML que carrega tudo (dados + lógica) sem servidor; abre com duplo-clique.
- **Gerador de relatório** — script que lê a camada analítica e emite o artefato de apresentação; reprodutível quando os dados mudam.
- **Grão limita o visual** — um filtro/quebra só existe se o dado tem aquela granularidade. Modele o mart no grão mais fino que suas perguntas exigem.
- **Agregação client-side** — com o grão fino embutido, o navegador soma pra cima (por mês, por departamento) sob demanda.
- **Render único como fonte da verdade da UI** — todos os controles convergem pra uma função que recomputa a tela inteira.

## Próximo passo

Os dashboards estão completos e interativos. Daqui, os caminhos naturais são aprofundar **testes no dbt** ([11](11-tests-no-dbt.md), a vir) ou explorar **lineage e materialização** ([12](12-lineage-materializacao.md), a vir).
