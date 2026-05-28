"""Gera dashboards HTML interativos (auto-contidos) a partir da camada Gold.

Lê o DuckDB em analytics/hr.duckdb, embute os dados como JSON nas paginas e
escreve dois arquivos em docs/analises/:

  - absenteismo_interativo.html  -> absenteismo com filtro de departamento
  - interjornada_curta.html      -> compliance (descanso < 11h entre jornadas)

Por que um gerador (e nao HTML escrito a mao): os dados ficam embutidos no
momento da geracao, entao basta rodar de novo quando a Gold mudar. As paginas
continuam auto-contidas (Chart.js via CDN), sem servidor.

Uso:
    cd ~/repos/hr-analytics && source .venv/bin/activate
    python scripts/gerar_dashboards.py
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parents[1]
DUCKDB = RAIZ / "analytics" / "hr.duckdb"
SAIDA = RAIZ / "docs" / "analises"

# CSS compartilhado (mesmo tema escuro dos dashboards anteriores).
CSS = """
  :root {
    --bg:#0f172a; --panel:#1e293b; --panel-2:#334155; --text:#f1f5f9;
    --muted:#94a3b8; --accent:#38bdf8; --good:#34d399; --warn:#fbbf24;
    --bad:#f87171; --purple:#a78bfa; --orange:#fb923c; --border:#334155;
  }
  * { box-sizing:border-box; }
  body { margin:0; padding:32px; background:var(--bg); color:var(--text);
    font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; line-height:1.5; }
  .container { max-width:1400px; margin:0 auto; }
  h1 { margin:0 0 4px; font-size:28px; font-weight:700; }
  h2.section { font-size:14px; font-weight:600; text-transform:uppercase; letter-spacing:.1em;
    color:var(--muted); margin:32px 0 12px; padding-bottom:8px; border-bottom:1px solid var(--border); }
  .subtitle { color:var(--muted); margin-bottom:16px; font-size:14px; }
  .toolbar { display:flex; align-items:center; gap:12px; margin:20px 0 8px; flex-wrap:wrap; }
  .toolbar label { font-size:13px; color:var(--muted); }
  select, input[type=search] { background:var(--panel); color:var(--text); border:1px solid var(--border);
    border-radius:8px; padding:8px 12px; font-size:14px; font-family:inherit; }
  select:focus, input:focus { outline:none; border-color:var(--accent); }
  .kpis { display:grid; grid-template-columns:repeat(5,1fr); gap:12px; margin-bottom:8px; }
  .kpi { background:var(--panel); border:1px solid var(--border); border-radius:12px; padding:16px; }
  .kpi .label { color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.05em; }
  .kpi .value { font-size:26px; font-weight:700; margin-top:4px; }
  .grid { display:grid; grid-template-columns:repeat(2,1fr); gap:16px; }
  .card { background:var(--panel); border:1px solid var(--border); border-radius:12px; padding:20px; }
  .card h3 { margin:0 0 8px; font-size:16px; font-weight:600; }
  .card .hint { color:var(--muted); font-size:12px; margin-bottom:12px; }
  .card.wide { grid-column:1 / -1; }
  canvas { max-height:320px; }
  canvas.tall { max-height:380px; }
  .insight { background:rgba(56,189,248,0.08); border-left:3px solid var(--accent);
    padding:12px 14px; border-radius:6px; margin-top:12px; font-size:13px; color:var(--text); }
  .insight strong { color:var(--accent); }
  .insight.warn { background:rgba(251,191,36,0.08); border-left-color:var(--warn); }
  .insight.warn strong { color:var(--warn); }
  .nav { margin:8px 0 0; }
  .nav a { color:var(--accent); text-decoration:none; font-size:14px; }
  .nav a:hover { text-decoration:underline; }
  table.dt { width:100%; border-collapse:collapse; font-size:13px; margin-top:8px; }
  table.dt th, table.dt td { text-align:left; padding:8px 10px; border-bottom:1px solid var(--border); }
  table.dt th { color:var(--muted); text-transform:uppercase; font-size:11px; letter-spacing:.05em; }
  table.dt tbody tr:hover { background:var(--panel-2); }
  .badge { display:inline-block; padding:2px 8px; border-radius:999px; background:var(--panel-2);
    font-size:11px; color:var(--muted); margin-left:8px; }
  .footer { margin-top:32px; color:var(--muted); font-size:12px; text-align:center; }
  table.dt tbody tr.clickable { cursor:pointer; }
  .overlay { position:fixed; inset:0; background:rgba(0,0,0,0.6); display:none;
    align-items:center; justify-content:center; padding:24px; z-index:50; }
  .overlay.open { display:flex; }
  .modal { background:var(--panel); border:1px solid var(--border); border-radius:14px;
    max-width:560px; width:100%; padding:24px; max-height:85vh; overflow:auto; }
  .modal h3 { margin:0 0 2px; font-size:20px; }
  .modal .sub { color:var(--muted); font-size:13px; margin-bottom:16px; }
  .modal .close { float:right; cursor:pointer; color:var(--muted); font-size:22px; line-height:1;
    background:none; border:none; }
  .modal .close:hover { color:var(--text); }
  .jornada { background:var(--panel-2); border-radius:10px; padding:14px; margin-bottom:12px; }
  .jornada .titulo { font-size:13px; font-weight:600; margin-bottom:8px; }
  .jornada .titulo .dia { color:var(--accent); }
  .batidas { display:flex; flex-wrap:wrap; gap:8px; }
  .batida { background:var(--panel); border:1px solid var(--border); border-radius:8px;
    padding:6px 10px; font-size:12px; }
  .batida .tipo { color:var(--muted); text-transform:uppercase; font-size:10px; letter-spacing:.04em; }
  .gap { text-align:center; color:var(--bad); font-weight:600; font-size:13px; margin:4px 0 12px; }
  .toggle { display:inline-flex; border:1px solid var(--border); border-radius:8px; overflow:hidden; margin-bottom:12px; }
  .toggle button { background:var(--panel); color:var(--muted); border:none; padding:6px 14px;
    font-size:13px; cursor:pointer; font-family:inherit; }
  .toggle button.active { background:var(--accent); color:#0f172a; font-weight:600; }
  th.sortable { cursor:pointer; user-select:none; white-space:nowrap; }
  th.sortable:hover { color:var(--text); }
  th.sortable .arr { font-size:10px; margin-left:4px; color:var(--accent); }
  button.btnreset { background:var(--panel); color:var(--text); border:1px solid var(--border);
    border-radius:8px; padding:8px 12px; font-size:13px; cursor:pointer; font-family:inherit; }
  button.btnreset:hover { border-color:var(--accent); color:var(--accent); }
"""

CHART_DEFAULTS = """
Chart.defaults.color = '#cbd5e1';
Chart.defaults.borderColor = '#334155';
Chart.defaults.font.family = '-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif';
const COR = { total:'rgba(56,189,248,0.35)', naoPlan:'#fbbf24', ferias:'#38bdf8',
  falta:'#f87171', atestado:'#fb923c', purple:'#a78bfa', accent:'#38bdf8', good:'#34d399', horas:'#199eb3' };
"""


def pagina_absenteismo(agg: list[dict]) -> str:
    dados = json.dumps(agg, ensure_ascii=False)
    js = """
const AGG = __AGG__;
const fmtPct = v => v.toFixed(1).replace('.', ',') + '%';
const depts = [...new Set(AGG.map(r => r.nome_departamento))].sort();
const meses = [...new Set(AGG.map(r => r.data.slice(0, 7)))].sort();

const sel = document.getElementById('filtroDepto');
sel.innerHTML = '<option value="__all__">Todos os departamentos</option>' +
  depts.map(d => `<option value="${d}">${d}</option>`).join('');

const dataDe = document.getElementById('dataDe');
const dataAte = document.getElementById('dataAte');
const btnReset = document.getElementById('btnReset');
const datas = AGG.map(r => r.data).sort();
dataDe.min = dataAte.min = datas[0];
dataDe.max = dataAte.max = datas[datas.length - 1];

const soma = (rows, k) => rows.reduce((a, r) => a + r[k], 0);
const taxa = (rows, k) => { const t = soma(rows, 'dias_total'); return t ? 100 * soma(rows, k) / t : 0; };

function agrupar(rows, key) {
  const g = {};
  rows.forEach(r => {
    const o = g[r[key]] || (g[r[key]] = { tot: 0, ausentes: 0, naoplan: 0, htrab: 0, dtrab: 0 });
    o.tot += r.dias_total; o.ausentes += r.dias_ausentes; o.naoplan += r.dias_nao_planejado;
    o.htrab += r.horas_trab_sum; o.dtrab += r.dias_trabalhados;
  });
  return g;
}

let rankChart, horasChart, trendChart, compChart;

function render() {
  const dept = sel.value;
  const de = dataDe.value, ate = dataAte.value;
  const rows = AGG.filter(r =>
    (!de || r.data >= de) && (!ate || r.data <= ate) &&
    (dept === '__all__' || r.nome_departamento === dept)
  );
  // Quando um departamento e selecionado, os visuais quebram por CARGO automaticamente.
  const dimKey = dept === '__all__' ? 'nome_departamento' : 'cargo';
  const escopo = dept === '__all__' ? 'departamento' : 'cargo';
  const escTxt = dept === '__all__' ? 'todos os departamentos' : dept;

  document.getElementById('kNaoPlan').textContent = fmtPct(taxa(rows, 'dias_nao_planejado'));
  document.getElementById('kFerias').textContent = fmtPct(taxa(rows, 'dias_ferias'));
  document.getElementById('kFaltas').textContent = soma(rows, 'dias_falta').toLocaleString('pt-BR');
  document.getElementById('kAtestados').textContent = soma(rows, 'dias_atestado').toLocaleString('pt-BR');
  document.getElementById('kInter').textContent = soma(rows, 'dias_interjornada_curta').toLocaleString('pt-BR');

  const g = agrupar(rows, dimKey);
  const rankLabels = Object.keys(g).sort((a, b) =>
    (g[b].tot ? g[b].naoplan / g[b].tot : 0) - (g[a].tot ? g[a].naoplan / g[a].tot : 0));
  const totalArr = rankLabels.map(k => +(g[k].tot ? 100 * g[k].ausentes / g[k].tot : 0).toFixed(2));
  const naoPlanArr = rankLabels.map(k => +(g[k].tot ? 100 * g[k].naoplan / g[k].tot : 0).toFixed(2));
  const horasLabels = Object.keys(g).sort((a, b) =>
    (g[b].dtrab ? g[b].htrab / g[b].dtrab : 0) - (g[a].dtrab ? g[a].htrab / g[a].dtrab : 0));
  const horasArr = horasLabels.map(k => +(g[k].dtrab ? g[k].htrab / g[k].dtrab : 0).toFixed(2));

  const trend = meses.map(m => {
    const r = rows.filter(x => x.data.slice(0, 7) === m);
    return { naoPlan: +taxa(r, 'dias_nao_planejado').toFixed(2), ferias: +taxa(r, 'dias_ferias').toFixed(2) };
  });
  const comp = [soma(rows, 'dias_ferias'), soma(rows, 'dias_falta'), soma(rows, 'dias_atestado')];

  if (!rankChart) {
    rankChart = new Chart(document.getElementById('cRanking'), {
      type: 'bar',
      data: { labels: rankLabels, datasets: [
        { label: 'Total (com férias)', data: totalArr, backgroundColor: COR.total, borderColor: COR.ferias, borderWidth: 1 },
        { label: 'Não-planejado (falta+atestado)', data: naoPlanArr, backgroundColor: COR.naoPlan } ] },
      options: { indexAxis: 'y', responsive: true, scales: { x: { beginAtZero: true, title: { display: true, text: '% de dias-jornada' } } } }
    });
    horasChart = new Chart(document.getElementById('cHoras'), {
      type: 'bar',
      data: { labels: horasLabels, datasets: [{ label: 'Horas/dia trabalhado', data: horasArr, backgroundColor: COR.horas }] },
      options: { indexAxis: 'y', responsive: true, scales: { x: { beginAtZero: true, title: { display: true, text: 'horas' } } } }
    });
    trendChart = new Chart(document.getElementById('cTendencia'), {
      type: 'line',
      data: { labels: meses, datasets: [
        { label: 'Não-planejado', data: trend.map(x => x.naoPlan), borderColor: COR.naoPlan, backgroundColor: 'rgba(251,191,36,0.1)', tension: .3, fill: true },
        { label: 'Férias', data: trend.map(x => x.ferias), borderColor: COR.ferias, backgroundColor: 'rgba(56,189,248,0.1)', tension: .3, fill: true } ] },
      options: { responsive: true, scales: { y: { beginAtZero: true, title: { display: true, text: '% de dias-jornada' } } } }
    });
    compChart = new Chart(document.getElementById('cComposicao'), {
      type: 'doughnut',
      data: { labels: ['Férias (planejado)', 'Falta', 'Atestado'], datasets: [{ data: comp, backgroundColor: [COR.ferias, COR.falta, COR.atestado], borderColor: '#1e293b', borderWidth: 2 }] },
      options: { responsive: true, plugins: { legend: { position: 'bottom' } } }
    });
  } else {
    rankChart.data.labels = rankLabels; rankChart.data.datasets[0].data = totalArr; rankChart.data.datasets[1].data = naoPlanArr; rankChart.update();
    horasChart.data.labels = horasLabels; horasChart.data.datasets[0].data = horasArr; horasChart.update();
    trendChart.data.datasets[0].data = trend.map(x => x.naoPlan); trendChart.data.datasets[1].data = trend.map(x => x.ferias); trendChart.update();
    compChart.data.datasets[0].data = comp; compChart.update();
  }

  document.getElementById('tituloRanking').textContent =
    'Absenteísmo por ' + escopo + (dept === '__all__' ? '' : ' em ' + dept) + ' — total vs não-planejado';
  document.getElementById('tituloHoras').textContent =
    'Horas médias por dia trabalhado — por ' + escopo + (dept === '__all__' ? '' : ' em ' + dept);
  document.getElementById('escopoTrend').textContent = escTxt;
  document.getElementById('escopoComp').textContent = escTxt;
  document.getElementById('insightRanking').innerHTML = dept === '__all__'
    ? '<strong>Enfermagem some do topo.</strong> Lidera o total (~11,8%), mas é quase tudo férias — seu não-planejado é meio da tabela. Quem mais falta sem planejar é <strong>TI</strong>. Olhar só o total levaria a gestão ao departamento errado.'
    : 'Comparando <strong>cargos dentro de ' + dept + '</strong>: barra clara inclui férias (planejado); barra escura é só falta + atestado (o KPI de gestão).';
}

sel.addEventListener('change', render);
dataDe.addEventListener('change', render);
dataAte.addEventListener('change', render);
btnReset.addEventListener('click', () => {
  sel.value = '__all__'; dataDe.value = ''; dataAte.value = ''; render();
});
render();
""".replace("__AGG__", dados)

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<title>Absenteísmo (interativo) — Todos Departamentos</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<style>{CSS}</style>
</head>
<body>
<div class="container">
  <h1>Absenteísmo <span class="badge">Interativo</span></h1>
  <div class="subtitle">Período: 2025-11 a 2026-04 · 10 departamentos · fonte: <code>agg_absenteismo_diario</code></div>
  <div class="nav"><a href="interjornada_curta.html">Painel de interjornada curta (compliance) →</a></div>

  <div class="toolbar">
    <label for="filtroDepto">Departamento:</label>
    <select id="filtroDepto"></select>
    <label for="dataDe">De:</label>
    <input type="date" id="dataDe">
    <label for="dataAte">Até:</label>
    <input type="date" id="dataAte">
    <button id="btnReset" class="btnreset">Limpar filtros</button>
  </div>

  <div class="kpis">
    <div class="kpi"><div class="label">Absent. não-planejado</div><div class="value" style="color:var(--warn)" id="kNaoPlan">—</div></div>
    <div class="kpi"><div class="label">Férias (planejado)</div><div class="value" style="color:var(--accent)" id="kFerias">—</div></div>
    <div class="kpi"><div class="label">Faltas</div><div class="value" style="color:var(--bad)" id="kFaltas">—</div></div>
    <div class="kpi"><div class="label">Atestados</div><div class="value" id="kAtestados">—</div></div>
    <div class="kpi"><div class="label">Interjornadas curtas</div><div class="value" style="color:var(--bad)" id="kInter">—</div></div>
  </div>

  <div class="insight">
    <strong>Por que separar planejado de não-planejado?</strong> Férias é ausência prevista (67,5% do total) — incluí-la infla a taxa e esconde o que a gestão precisa agir. O KPI de gestão é o <strong>não-planejado</strong> (falta + atestado). Ao selecionar um departamento, os gráficos quebram por <strong>cargo</strong> automaticamente.
  </div>

  <h2 class="section">O ranking muda quando se remove férias</h2>
  <div class="grid">
    <div class="card wide">
      <h3 id="tituloRanking">Absenteísmo por departamento — total vs não-planejado</h3>
      <div class="hint">Barra clara = total (com férias); escura = só não-planejado. Respeita os filtros; com um departamento selecionado, quebra por cargo.</div>
      <canvas id="cRanking" class="tall"></canvas>
      <div class="insight warn" id="insightRanking"></div>
    </div>
  </div>

  <h2 class="section">Tendência e composição — <span id="escopoTrend">todos os departamentos</span></h2>
  <div class="grid">
    <div class="card">
      <h3>Taxa mensal — não-planejado vs férias</h3>
      <div class="hint">% de dias-jornada do mês. Atualiza com o filtro.</div>
      <canvas id="cTendencia"></canvas>
    </div>
    <div class="card">
      <h3>Composição das ausências — <span id="escopoComp">todos</span></h3>
      <div class="hint">Só os não-planejados (falta+atestado) entram no KPI de gestão.</div>
      <canvas id="cComposicao"></canvas>
    </div>
  </div>

  <h2 class="section">Carga horária</h2>
  <div class="grid">
    <div class="card wide">
      <h3 id="tituloHoras">Horas médias por dia trabalhado — por departamento</h3>
      <div class="hint">Média ponderada só de dias trabalhados (exclui ausências). Respeita os filtros; com um departamento selecionado, quebra por cargo.</div>
      <canvas id="cHoras"></canvas>
      <div class="insight">
        Plantões 12x36 (Enfermagem, Tecnico_Apoio) puxam a média pra cima; as áreas administrativas ficam em ~8h (jornada com almoço descontado).
      </div>
    </div>
  </div>

  <div class="footer">
    Gerado por <code>scripts/gerar_dashboards.py</code> a partir do mart <code>agg_absenteismo_diario</code> (Gold).<br>
    Chart.js 4 (CDN) · página auto-contida · dados embutidos · filtro client-side.
  </div>
</div>
<script>
{CHART_DEFAULTS}
{js}
</script>
</body>
</html>
"""


def pagina_interjornada(inter: list[dict]) -> str:
    dados = json.dumps(inter, ensure_ascii=False)
    js = """
const INTER = __INTER__;
const depts = [...new Set(INTER.map(r => r.nome_departamento))].sort();
const meses = [...new Set(INTER.map(r => r.ano_mes))].sort();

const sel = document.getElementById('filtroDepto');
sel.innerHTML = '<option value="__all__">Todos os departamentos</option>' +
  depts.map(d => `<option value="${d}">${d}</option>`).join('');

let deptChart, mesChart, listaAtual = [];
let dimAtual = 'nome_departamento';
let sortCol = 'data', sortDir = 'desc';

function cmp(a, b, col, dir, tipo) {
  let va = a[col], vb = b[col];
  if (tipo === 'num') {
    if (va == null) return 1;        // nulos sempre no fim
    if (vb == null) return -1;
    return dir === 'asc' ? va - vb : vb - va;
  }
  va = (va || '').toString(); vb = (vb || '').toString();
  return dir === 'asc' ? va.localeCompare(vb, 'pt-BR') : vb.localeCompare(va, 'pt-BR');
}

function render() {
  const dept = sel.value;
  const termo = busca.value;
  const de = dataDe.value, ate = dataAte.value;
  let rows = INTER.filter(r =>
    (dept === '__all__' || r.nome_departamento === dept) &&
    (!de || r.data >= de) && (!ate || r.data <= ate)
  );
  document.getElementById('kEventos').textContent = rows.length.toLocaleString('pt-BR');
  document.getElementById('kFunc').textContent = new Set(rows.map(r => r.funcionario)).size.toLocaleString('pt-BR');
  document.getElementById('kDeptos').textContent = new Set(rows.map(r => r.nome_departamento)).size;
  const desc = rows.map(r => r.horas_descanso).filter(v => v != null);
  const mediaDesc = desc.length ? desc.reduce((a, b) => a + b, 0) / desc.length : 0;
  document.getElementById('kDescanso').textContent = mediaDesc.toFixed(1).replace('.', ',') + 'h';

  const grupos = {};
  rows.forEach(r => { const k = r[dimAtual]; grupos[k] = (grupos[k] || 0) + 1; });
  const dimLabels = Object.keys(grupos).sort((a, b) => grupos[b] - grupos[a]);
  const dimData = dimLabels.map(k => grupos[k]);
  document.getElementById('tituloDim').textContent = 'Eventos por ' + (dimAtual === 'cargo' ? 'cargo' : 'departamento');
  const porMes = meses.map(m => rows.filter(r => r.ano_mes === m).length);

  if (!deptChart) {
    deptChart = new Chart(document.getElementById('cDepto'), {
      type: 'bar',
      data: { labels: dimLabels, datasets: [{ label: 'Eventos', data: dimData, backgroundColor: COR.naoPlan }] },
      options: { indexAxis: 'y', responsive: true, scales: { x: { beginAtZero: true } } }
    });
    mesChart = new Chart(document.getElementById('cMes'), {
      type: 'line',
      data: { labels: meses, datasets: [{ label: 'Eventos', data: porMes, borderColor: '#f87171', backgroundColor: 'rgba(248,113,113,0.1)', tension: .3, fill: true }] },
      options: { responsive: true, scales: { y: { beginAtZero: true } } }
    });
  } else {
    deptChart.data.labels = dimLabels; deptChart.data.datasets[0].data = dimData; deptChart.update();
    mesChart.data.datasets[0].data = porMes; mesChart.update();
  }

  const t = (termo || '').toLowerCase();
  const lista = rows.filter(r => !t || r.funcionario.toLowerCase().includes(t) || r.cargo.toLowerCase().includes(t));
  const tipoCol = sortCol === 'horas_descanso' ? 'num' : 'str';
  lista.sort((a, b) => cmp(a, b, sortCol, sortDir, tipoCol));
  listaAtual = lista;
  const tb = document.getElementById('tbody');
  tb.innerHTML = listaAtual.map((r, i) => {
    const desc = r.horas_descanso != null ? r.horas_descanso.toFixed(1).replace('.', ',') + 'h' : '—';
    return `<tr class="clickable" data-idx="${i}"><td>${r.data}</td><td>${r.funcionario}</td><td>${r.cargo}</td><td>${r.nome_departamento}</td><td style="color:var(--bad)">${desc}</td></tr>`;
  }).join('');
  document.getElementById('contagem').textContent = lista.length;

  document.querySelectorAll('th.sortable').forEach(th => {
    const arr = th.querySelector('.arr');
    arr.textContent = th.dataset.col === sortCol ? (sortDir === 'asc' ? '▲' : '▼') : '';
  });
}

const busca = document.getElementById('busca');
const dataDe = document.getElementById('dataDe');
const dataAte = document.getElementById('dataAte');
const btnReset = document.getElementById('btnReset');

// Limita o calendario ao periodo disponivel nos dados
const datas = INTER.map(r => r.data).sort();
dataDe.min = dataAte.min = datas[0];
dataDe.max = dataAte.max = datas[datas.length - 1];

sel.addEventListener('change', render);
busca.addEventListener('input', render);
dataDe.addEventListener('change', render);
dataAte.addEventListener('change', render);
btnReset.addEventListener('click', () => {
  sel.value = '__all__';
  busca.value = '';
  dataDe.value = '';
  dataAte.value = '';
  dimAtual = 'nome_departamento';
  document.querySelectorAll('.toggle button').forEach(b => b.classList.toggle('active', b.dataset.dim === dimAtual));
  sortCol = 'data'; sortDir = 'desc';
  render();
});

// Modal de detalhe da ocorrencia
const overlay = document.getElementById('overlay');
const modal = document.getElementById('modal');

function jornadaHtml(titulo, dia, batidas) {
  const chips = (batidas && batidas.length)
    ? batidas.map(b => `<div class="batida"><div class="tipo">${b.tipo}${b.turno ? ' · ' + b.turno : ''}</div>${b.hora}</div>`).join('')
    : '<div class="batida">sem batidas registradas</div>';
  return `<div class="jornada"><div class="titulo">${titulo} <span class="dia">${dia || '—'}</span></div><div class="batidas">${chips}</div></div>`;
}

function abrirModal(o) {
  const desc = o.horas_descanso != null ? o.horas_descanso.toFixed(1).replace('.', ',') + 'h' : 'indisponível (entrada esquecida)';
  modal.innerHTML =
    `<button class="close" aria-label="Fechar">&times;</button>` +
    `<h3>${o.funcionario}</h3>` +
    `<div class="sub">${o.cargo} · ${o.nome_departamento}</div>` +
    jornadaHtml('Dia 1 — jornada anterior', o.data1, o.b1) +
    `<div class="gap">↓ descanso de ${desc} (mínimo legal: 11h) ↓</div>` +
    jornadaHtml('Dia 2 — jornada que viola o descanso', o.data, o.b2);
  modal.querySelector('.close').addEventListener('click', fecharModal);
  overlay.classList.add('open');
}
function fecharModal() { overlay.classList.remove('open'); }

document.getElementById('tbody').addEventListener('click', e => {
  const tr = e.target.closest('tr.clickable');
  if (tr) abrirModal(listaAtual[+tr.dataset.idx]);
});
overlay.addEventListener('click', e => { if (e.target === overlay) fecharModal(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape') fecharModal(); });

// Ordenacao ao clicar no cabecalho (1o clique = crescente; mesmo clique alterna)
document.querySelectorAll('th.sortable').forEach(th => {
  th.addEventListener('click', () => {
    const col = th.dataset.col;
    if (sortCol === col) sortDir = sortDir === 'asc' ? 'desc' : 'asc';
    else { sortCol = col; sortDir = 'asc'; }
    render();
  });
});

// Toggle da dimensao do grafico (departamento <-> cargo)
document.querySelectorAll('.toggle button').forEach(btn => {
  btn.addEventListener('click', () => {
    dimAtual = btn.dataset.dim;
    document.querySelectorAll('.toggle button').forEach(b => b.classList.toggle('active', b === btn));
    render();
  });
});

render();
""".replace("__INTER__", dados)

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<title>Interjornada curta (compliance) — CLT art. 66</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<style>{CSS}</style>
</head>
<body>
<div class="container">
  <h1>Interjornada curta <span class="badge">Compliance</span></h1>
  <div class="subtitle">Descanso menor que 11h entre jornadas — risco trabalhista (CLT art. 66). Fonte: <code>fct_jornada_diaria</code> + dimensões.</div>
  <div class="nav"><a href="absenteismo_interativo.html">← Voltar para Absenteísmo</a></div>

  <div class="toolbar">
    <label for="filtroDepto">Departamento:</label>
    <select id="filtroDepto"></select>
    <label for="dataDe">De:</label>
    <input type="date" id="dataDe">
    <label for="dataAte">Até:</label>
    <input type="date" id="dataAte">
    <button id="btnReset" class="btnreset">Limpar filtros</button>
  </div>

  <div class="kpis" style="grid-template-columns:repeat(4,1fr)">
    <div class="kpi"><div class="label">Eventos no período</div><div class="value" style="color:var(--bad)" id="kEventos">—</div></div>
    <div class="kpi"><div class="label">Funcionários afetados</div><div class="value" id="kFunc">—</div></div>
    <div class="kpi"><div class="label">Departamentos</div><div class="value" id="kDeptos">—</div></div>
    <div class="kpi"><div class="label">Descanso médio</div><div class="value" style="color:var(--bad)" id="kDescanso">—</div></div>
  </div>

  <div class="insight warn">
    <strong>O que é:</strong> a CLT (art. 66) exige no mínimo 11h de descanso entre duas jornadas. Cada linha é o <strong>dia 2</strong> — a jornada que começa cedo demais depois da anterior. Clique numa linha pra ver o <em>período completo</em> (batidas do dia 1 e do dia 2) no detalhe. O descanso aqui gira em torno de 8h, abaixo das 11h exigidas.
  </div>

  <div class="grid">
    <div class="card">
      <h3 id="tituloDim">Eventos por departamento</h3>
      <div class="hint">Respeita o filtro do topo. Alterne a dimensão:</div>
      <div class="toggle">
        <button id="btnDepto" class="active" data-dim="nome_departamento">Departamento</button>
        <button id="btnCargo" data-dim="cargo">Cargo</button>
      </div>
      <canvas id="cDepto"></canvas>
    </div>
    <div class="card">
      <h3>Evolução mensal</h3>
      <div class="hint">Atualiza com o filtro.</div>
      <canvas id="cMes"></canvas>
    </div>
  </div>

  <h2 class="section">Lista de ocorrências (<span id="contagem">0</span>)</h2>
  <div class="card wide">
    <div class="toolbar">
      <input type="search" id="busca" placeholder="Buscar por funcionário ou cargo...">
    </div>
    <div class="hint">Clique em uma linha para ver os detalhes da ocorrência (batidas dos dois dias).</div>
    <table class="dt">
      <thead><tr>
        <th class="sortable" data-col="data" data-type="str">Data (dia 2)<span class="arr"></span></th>
        <th class="sortable" data-col="funcionario" data-type="str">Funcionário<span class="arr"></span></th>
        <th class="sortable" data-col="cargo" data-type="str">Cargo<span class="arr"></span></th>
        <th class="sortable" data-col="nome_departamento" data-type="str">Departamento<span class="arr"></span></th>
        <th class="sortable" data-col="horas_descanso" data-type="num">Descanso<span class="arr"></span></th>
      </tr></thead>
      <tbody id="tbody"></tbody>
    </table>
  </div>

  <div class="footer">
    Gerado por <code>scripts/gerar_dashboards.py</code> a partir da Gold.<br>
    Chart.js 4 (CDN) · página auto-contida · dados embutidos · filtro client-side.
  </div>
</div>

<div class="overlay" id="overlay">
  <div class="modal" id="modal"></div>
</div>
<script>
{CHART_DEFAULTS}
{js}
</script>
</body>
</html>
"""


def main() -> None:
    con = duckdb.connect(str(DUCKDB), read_only=True)

    # Painel de absenteismo: le do mart DIARIO x depto x cargo (permite filtro por
    # dia e quebra por cargo). Strings: data/depto/cargo; horas_trab_sum e float; resto int.
    agg_cols = [
        "data", "nome_departamento", "cargo", "dias_total", "dias_trabalhados",
        "dias_ausentes", "dias_ferias", "dias_falta", "dias_atestado",
        "dias_nao_planejado", "horas_trab_sum", "dias_interjornada_curta",
    ]
    agg_rows = con.sql(
        """
        select strftime(data, '%Y-%m-%d') as data, nome_departamento, cargo,
               dias_total::int, dias_trabalhados::int, dias_ausentes::int, dias_ferias::int,
               dias_falta::int, dias_atestado::int, dias_nao_planejado::int,
               horas_trab_sum, dias_interjornada_curta::int
        from main_gold.agg_absenteismo_diario
        order by data, nome_departamento, cargo
        """
    ).fetchall()
    _agg_str = ("data", "nome_departamento", "cargo")
    agg = [
        {c: (v if c in _agg_str else (float(v) if c == "horas_trab_sum" else int(v)))
         for c, v in zip(agg_cols, r)}
        for r in agg_rows
    ]

    # A flag eh_interjornada_curta fica no DIA 2 (a jornada que comeca cedo demais
    # apos a anterior). Aqui reconstruimos o periodo de descanso pelo timestamp real:
    #   saida_ant  = ultima 'saida' antes da entrada do dia 2 (fim da jornada do dia 1)
    #   entrada    = primeira 'entrada' do dia 2
    #   horas_descanso = entrada - saida_ant  (nulo se a entrada foi esquecida)
    inter_cols = ["data", "ano_mes", "funcionario", "cargo", "nome_departamento",
                  "saida_ant", "entrada", "horas_descanso", "id_funcionario", "data1"]
    inter_rows = con.sql(
        """
        with ponto as (
            select fp.momento, fp.tipo_batida, fp.data_referencia, df.id_funcionario
            from main_gold.fct_ponto fp
            join main_gold.dim_funcionario df on fp.sk_funcionario = df.sk_funcionario
        ),
        flag as (
            select f.id_funcionario, j.data
            from main_gold.fct_jornada_diaria j
            join main_gold.dim_funcionario f on j.sk_funcionario = f.sk_funcionario
            where j.eh_interjornada_curta
        ),
        ent as (
            select fl.id_funcionario, fl.data,
                   min(case when p.tipo_batida = 'entrada' then p.momento end) as entrada_flag
            from flag fl
            join ponto p
              on p.id_funcionario = fl.id_funcionario and p.data_referencia = fl.data
            group by 1, 2
        ),
        calc as (
            select e.*,
                   (select max(p2.momento) from ponto p2
                     where p2.id_funcionario = e.id_funcionario
                       and p2.tipo_batida = 'saida'
                       and p2.momento < e.entrada_flag) as saida_ant
            from ent e
        )
        select strftime(c.data, '%Y-%m-%d')               as "data",
               strftime(c.data, '%Y-%m')                  as ano_mes,
               f.nome_completo                            as funcionario,
               f.cargo,
               f.departamento                             as nome_departamento,
               strftime(c.saida_ant, '%d/%m %H:%M')       as saida_ant,
               strftime(c.entrada_flag, '%d/%m %H:%M')    as entrada,
               round(extract(epoch from (c.entrada_flag - c.saida_ant)) / 3600.0, 1) as horas_descanso,
               c.id_funcionario,
               strftime((select max(p3.data_referencia) from ponto p3
                          where p3.id_funcionario = c.id_funcionario
                            and p3.data_referencia < c.data), '%Y-%m-%d') as data1
        from calc c
        join main_gold.dim_funcionario f
          on c.id_funcionario = f.id_funcionario and f.eh_versao_atual
        order by c.data
        """
    ).fetchall()
    inter = [
        {c: (float(v) if c == "horas_descanso" and v is not None else v) for c, v in zip(inter_cols, r)}
        for r in inter_rows
    ]

    # Batidas dos dias 1 e 2 de cada ocorrencia, pro modal de detalhe.
    ids = sorted({o["id_funcionario"] for o in inter})
    lista_ids = ", ".join(f"'{i}'" for i in ids)
    idx: dict[tuple[str, str], list[dict]] = {}
    if ids:
        for fid, dref, hora, tipo, turno in con.sql(
            f"""
            select df.id_funcionario, strftime(fp.data_referencia, '%Y-%m-%d') as dref,
                   strftime(fp.momento, '%d/%m %H:%M') as hora, fp.tipo_batida, fp.turno
            from main_gold.fct_ponto fp
            join main_gold.dim_funcionario df on fp.sk_funcionario = df.sk_funcionario
            where df.id_funcionario in ({lista_ids})
            order by fp.momento
            """
        ).fetchall():
            idx.setdefault((fid, dref), []).append({"hora": hora, "tipo": tipo, "turno": turno})

    for o in inter:
        fid = o.pop("id_funcionario")
        o["b1"] = idx.get((fid, o["data1"]), [])
        o["b2"] = idx.get((fid, o["data"]), [])

    con.close()

    SAIDA.mkdir(parents=True, exist_ok=True)
    (SAIDA / "absenteismo_interativo.html").write_text(pagina_absenteismo(agg), encoding="utf-8")
    (SAIDA / "interjornada_curta.html").write_text(pagina_interjornada(inter), encoding="utf-8")

    print(f"OK: {len(agg)} linhas agg, {len(inter)} eventos de interjornada")
    print(f"  -> {SAIDA / 'absenteismo_interativo.html'}")
    print(f"  -> {SAIDA / 'interjornada_curta.html'}")


if __name__ == "__main__":
    main()
