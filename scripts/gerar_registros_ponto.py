"""
Gerador completo — Registros de Ponto / todos os 10 departamentos
Periodo: 2025-11-01 a 2026-04-30 (6 meses corridos).

Ritmos por departamento:
- admin_8h        : 8h seg-sex, 4 batidas (08:00, 12:00, 13:00, 17:00)
                    Administrativo, Faturamento, TI + todos topo/meio
- diurno_2t       : 2 turnos manha (06-14) + tarde (14-22), seg-dom
                    Hotelaria
- rev_24x7        : 3 turnos manha/tarde/noite, noite = 50% dos outros
                    Suprimentos, Manutencao, Assistencial, Eng. Clinica, Tec_Apoio
- rev_12x36       : 2 turnos diurno (07-19) / noturno (19-07), escala 1 on / 1 off
                    noturno = 50% do diurno
                    Enfermagem + Tecnico de Enfermagem (em Tec_Apoio)

Ruidos: atraso, falta, atestado, ferias (30d), esquecimento, plantao
prolongado (8-13 dias), interjornada curta (5-9h).

Saidas:
- data/generated/registros_ponto.csv
- data/generated/ausencias.csv
"""

from __future__ import annotations

import csv
import random
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, fields
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Optional

from faker import Faker

# ---------------------------------------------------------------------------
# Seed
# ---------------------------------------------------------------------------

random.seed(42)
Faker.seed(42)
fake = Faker("pt_BR")

# ---------------------------------------------------------------------------
# Periodo
# ---------------------------------------------------------------------------

PERIODO_INICIO = date(2025, 11, 1)
PERIODO_FIM = date(2026, 4, 30)

FUNCIONARIOS_CSV = Path("~/repos/hr-analytics/data/generated/funcionarios.csv").expanduser()
OUT_PONTO = Path("~/repos/hr-analytics/data/generated/registros_ponto.csv").expanduser()
OUT_AUSENCIAS = Path("~/repos/hr-analytics/data/generated/ausencias.csv").expanduser()

# ---------------------------------------------------------------------------
# Ritmo por departamento + override por cargo
# ---------------------------------------------------------------------------

RITMO_POR_DEPT = {
    "Administrativo": "admin_8h",
    "Faturamento": "admin_8h",
    "TI": "admin_8h",
    "Hotelaria": "diurno_2t",
    "Suprimentos": "rev_24x7",
    "Manutencao": "rev_24x7",
    "Assistencial": "rev_24x7",
    "Engenharia_Clinica": "rev_24x7",
    "Tecnico_Apoio": "rev_24x7",
    "Enfermagem": "rev_12x36",
}

# Override por cargo (precedencia sobre departamento)
RITMO_POR_CARGO = {
    "Técnico de Enfermagem": "rev_12x36",
}

# Niveis topo/meio sempre administrativo, independente do depto
NIVEIS_ADMIN = {"topo", "meio"}

# ---------------------------------------------------------------------------
# Janelas de turno
# ---------------------------------------------------------------------------

ADM_BATIDAS = (time(8, 0), time(12, 0), time(13, 0), time(17, 0))

TURNOS_24x7 = {
    "manha": (time(6, 0), time(14, 0)),
    "tarde": (time(14, 0), time(22, 0)),
    "noite": (time(22, 0), time(6, 0)),
}

TURNOS_DIURNO_2T = {
    "manha": (time(6, 0), time(14, 0)),
    "tarde": (time(14, 0), time(22, 0)),
}

TURNOS_12x36 = {
    "diurno": (time(7, 0), time(19, 0)),
    "noturno": (time(19, 0), time(7, 0)),
}

# ---------------------------------------------------------------------------
# Probabilidades / parametros de ruido
# ---------------------------------------------------------------------------

PROB_ATRASO = 0.10
PROB_FALTA = 0.02
PROB_ATESTADO = 0.01
PROB_ESQUECIMENTO = 0.005
PROB_PLANTAO_EXTRA_FDS = 0.03
PROB_INTERJORNADA_CURTA = 0.02
PROB_TRABALHA_FDS_24x7 = 0.50
PROB_TRABALHA_FDS_HOTELARIA = 0.70
PROB_FERIAS_MENSAL = 0.05  # 5% dos ativos iniciam ferias por mes

# ---------------------------------------------------------------------------
# Dataclasses de saida
# ---------------------------------------------------------------------------

@dataclass
class Batida:
    id_batida: str
    id_funcionario: str
    departamento: str
    cargo: str
    ritmo: str
    data_referencia: str
    timestamp: str
    tipo_batida: str
    turno: str
    observacao: str

@dataclass
class Ausencia:
    id_ausencia: str
    id_funcionario: str
    departamento: str
    data: str
    tipo: str

# ---------------------------------------------------------------------------
# Carregamento + classificacao
# ---------------------------------------------------------------------------

def validar_csv_canonico(caminho: Path) -> None:
    """
    Garante que o CSV está no formato canônico (vírgula simples, sem padding).
    Se foi reformatado por extensão de editor (ex: Rainbow CSV Align), aborta
    com instrução clara. Ver: docs/decisions.md (2026-05-14 — armadilha CSV).
    """
    with caminho.open("r", encoding="utf-8") as fh:
        header = fh.readline()
    if ", " in header:
        raise RuntimeError(
            f"\n  ERRO: {caminho} parece estar reformatado (delimitador `, ` em vez de `,`).\n"
            f"  Provável causa: extensão do editor (ex: Rainbow CSV → Align) reformatou o CSV.\n"
            f"  Solução: regenerar o CSV rodando o script gerador correspondente."
        )


def carregar_funcionarios() -> list[dict]:
    validar_csv_canonico(FUNCIONARIOS_CSV)
    with FUNCIONARIOS_CSV.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def elegiveis_para_ponto(funcionarios: list[dict]) -> list[dict]:
    out = []
    for f in funcionarios:
        if f["situacao"] != "ativo":
            continue
        if date.fromisoformat(f["data_admissao"]) > PERIODO_INICIO:
            continue
        out.append(f)
    return out


def classificar_ritmo(funcionario: dict) -> str:
    if funcionario["nivel"] in NIVEIS_ADMIN:
        return "admin_8h"
    # override por cargo
    if funcionario["cargo"] in RITMO_POR_CARGO:
        return RITMO_POR_CARGO[funcionario["cargo"]]
    return RITMO_POR_DEPT[funcionario["departamento"]]

# ---------------------------------------------------------------------------
# Atribuicao de turnos
# ---------------------------------------------------------------------------

def atribuir_turnos_24x7(funcionarios: list[dict]) -> dict[str, str]:
    """noturno = 50% dos outros -> manha:tarde:noite = 2:2:1."""
    embaralhado = funcionarios[:]
    random.shuffle(embaralhado)
    turnos = {}
    for i, f in enumerate(embaralhado):
        r = i % 5
        if r in (0, 1):
            turnos[f["id_funcionario"]] = "manha"
        elif r in (2, 3):
            turnos[f["id_funcionario"]] = "tarde"
        else:
            turnos[f["id_funcionario"]] = "noite"
    return turnos


def atribuir_turnos_diurno_2t(funcionarios: list[dict]) -> dict[str, str]:
    """50% manha, 50% tarde."""
    embaralhado = funcionarios[:]
    random.shuffle(embaralhado)
    return {
        f["id_funcionario"]: ("manha" if i % 2 == 0 else "tarde")
        for i, f in enumerate(embaralhado)
    }


def atribuir_turnos_12x36(funcionarios: list[dict]) -> dict[str, tuple[str, str]]:
    """
    noturno = 50% do diurno -> diurno:noturno = 2:1.
    grupo A trabalha dias impares, B dias pares -> alternancia 1 on / 1 off.
    Retorna {id: (turno, grupo)}.
    """
    embaralhado = funcionarios[:]
    random.shuffle(embaralhado)
    out = {}
    for i, f in enumerate(embaralhado):
        # turno: 2/3 diurno, 1/3 noturno
        turno = "diurno" if i % 3 != 2 else "noturno"
        grupo = "A" if i % 2 == 0 else "B"
        out[f["id_funcionario"]] = (turno, grupo)
    return out

# ---------------------------------------------------------------------------
# Planejamento de ferias
# ---------------------------------------------------------------------------

def planejar_ferias(elegiveis: list[dict]) -> dict[str, tuple[date, date]]:
    """A cada mes, PROB_FERIAS_MENSAL dos ativos sem ferias entram em bloco 30d."""
    ferias: dict[str, tuple[date, date]] = {}
    pool = [f["id_funcionario"] for f in elegiveis]

    cursor = PERIODO_INICIO.replace(day=1)
    while cursor <= PERIODO_FIM:
        # candidatos: ativos sem ferias ainda planejadas
        disponiveis = [fid for fid in pool if fid not in ferias]
        n = int(len(disponiveis) * PROB_FERIAS_MENSAL)
        sorteados = random.sample(disponiveis, min(n, len(disponiveis)))

        ult_dia_mes = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        for fid in sorteados:
            dia_inicio = random.randint(1, min(15, ult_dia_mes.day))
            inicio = cursor.replace(day=dia_inicio)
            fim = inicio + timedelta(days=29)
            ferias[fid] = (inicio, fim)

        # proximo mes
        cursor = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
    return ferias


def esta_de_ferias(fid: str, dia: date, ferias: dict[str, tuple[date, date]]) -> bool:
    janela = ferias.get(fid)
    if not janela:
        return False
    return janela[0] <= dia <= janela[1]

# ---------------------------------------------------------------------------
# Helpers de batida
# ---------------------------------------------------------------------------

def jitter_minutos(base: time, atraso: int = 0, ruido_max: int = 3) -> time:
    delta = random.randint(-ruido_max, ruido_max) + atraso
    dt = datetime.combine(date(2000, 1, 1), base) + timedelta(minutes=delta)
    return dt.time()


def fazer_batida(
    fid: str, dep: str, cargo: str, ritmo: str,
    data_ref: date, ts: datetime, tipo: str, turno: str, obs: str = "",
) -> Batida:
    return Batida(
        id_batida=str(uuid.uuid4()),
        id_funcionario=fid,
        departamento=dep,
        cargo=cargo,
        ritmo=ritmo,
        data_referencia=data_ref.isoformat(),
        timestamp=ts.strftime("%Y-%m-%d %H:%M:%S"),
        tipo_batida=tipo,
        turno=turno,
        observacao=obs,
    )


def maybe_esquecimento(batidas: list[Batida], preserva_entrada: bool = False) -> list[Batida]:
    if not batidas or random.random() >= PROB_ESQUECIMENTO:
        return batidas
    indices = list(range(len(batidas)))
    if preserva_entrada:
        indices = indices[1:]
    if not indices:
        return batidas
    batidas.pop(random.choice(indices))
    return batidas

# ---------------------------------------------------------------------------
# Geradores por ritmo
# ---------------------------------------------------------------------------

def batidas_admin(f: dict, dia: date, ritmo: str) -> list[Batida]:
    atraso = random.randint(5, 15) if random.random() < PROB_ATRASO else 0
    horas = [
        jitter_minutos(ADM_BATIDAS[0], atraso=atraso, ruido_max=2),
        jitter_minutos(ADM_BATIDAS[1]),
        jitter_minutos(ADM_BATIDAS[2]),
        jitter_minutos(ADM_BATIDAS[3]),
    ]
    tipos = ["entrada", "saida_almoco", "volta_almoco", "saida"]
    obs_entrada = f"atraso_{atraso}min" if atraso else ""

    batidas = [
        fazer_batida(
            f["id_funcionario"], f["departamento"], f["cargo"], ritmo,
            dia, datetime.combine(dia, h), tipo, "administrativo",
            obs_entrada if tipo == "entrada" else "",
        )
        for tipo, h in zip(tipos, horas)
    ]
    return maybe_esquecimento(batidas, preserva_entrada=True)


def batidas_2_pontos(
    f: dict, dia: date, ritmo: str, turno: str,
    hora_in: time, hora_out: time,
    cruza_dia: bool, obs_extra: str = "",
) -> list[Batida]:
    atraso = random.randint(5, 15) if random.random() < PROB_ATRASO else 0
    t_in = jitter_minutos(hora_in, atraso=atraso, ruido_max=2)
    t_out = jitter_minutos(hora_out, ruido_max=4)

    ts_in = datetime.combine(dia, t_in)
    ts_out = datetime.combine(dia + timedelta(days=1) if cruza_dia else dia, t_out)

    obs_in = f"atraso_{atraso}min" if atraso else ""
    if obs_extra:
        obs_in = f"{obs_in};{obs_extra}" if obs_in else obs_extra

    batidas = [
        fazer_batida(
            f["id_funcionario"], f["departamento"], f["cargo"], ritmo,
            dia, ts_in, "entrada", turno, obs_in,
        ),
        fazer_batida(
            f["id_funcionario"], f["departamento"], f["cargo"], ritmo,
            dia, ts_out, "saida", turno, obs_extra,
        ),
    ]
    return maybe_esquecimento(batidas)

# ---------------------------------------------------------------------------
# Iteracao por funcionario
# ---------------------------------------------------------------------------

def iter_dias(inicio: date, fim: date):
    cursor = inicio
    while cursor <= fim:
        yield cursor
        cursor += timedelta(days=1)


def gerar_admin(f: dict, ritmo: str, ferias) -> tuple[list[Batida], list[Ausencia]]:
    batidas, ausencias = [], []
    for dia in iter_dias(PERIODO_INICIO, PERIODO_FIM):
        if dia.weekday() >= 5:
            continue
        if esta_de_ferias(f["id_funcionario"], dia, ferias):
            ausencias.append(Ausencia(str(uuid.uuid4()), f["id_funcionario"], f["departamento"], dia.isoformat(), "ferias"))
            continue
        roll = random.random()
        if roll < PROB_FALTA:
            ausencias.append(Ausencia(str(uuid.uuid4()), f["id_funcionario"], f["departamento"], dia.isoformat(), "falta"))
            continue
        if roll < PROB_FALTA + PROB_ATESTADO:
            ausencias.append(Ausencia(str(uuid.uuid4()), f["id_funcionario"], f["departamento"], dia.isoformat(), "atestado"))
            continue
        batidas.extend(batidas_admin(f, dia, ritmo))
    return batidas, ausencias


def escolher_turno_interjornada_curta_24x7(ultimo_fim: datetime, dia: date) -> Optional[str]:
    candidatos = []
    for nome, (h_in, _) in TURNOS_24x7.items():
        entrada = datetime.combine(dia, h_in)
        gap = (entrada - ultimo_fim).total_seconds() / 3600
        if 5 <= gap < 9:
            candidatos.append(nome)
    return random.choice(candidatos) if candidatos else None


def gerar_24x7(f: dict, ritmo: str, turno_habitual: str, ferias) -> tuple[list[Batida], list[Ausencia]]:
    fid = f["id_funcionario"]
    batidas, ausencias = [], []
    ultimo_fim: Optional[datetime] = None
    streak = 0
    streak_alvo: Optional[int] = None

    for dia in iter_dias(PERIODO_INICIO, PERIODO_FIM):
        if esta_de_ferias(fid, dia, ferias):
            ausencias.append(Ausencia(str(uuid.uuid4()), fid, f["departamento"], dia.isoformat(), "ferias"))
            ultimo_fim, streak, streak_alvo = None, 0, None
            continue

        eh_fds = dia.weekday() >= 5
        obs_extra = ""
        trabalha = (random.random() < PROB_TRABALHA_FDS_24x7) if eh_fds else True

        # descanso semanal + plantao prolongado
        if trabalha and streak >= 6:
            if streak_alvo is None and random.random() < PROB_PLANTAO_EXTRA_FDS:
                streak_alvo = random.randint(8, 13)
            if streak_alvo is not None and streak < streak_alvo:
                obs_extra = "plantao_extra"
            else:
                trabalha = False
                streak_alvo = None

        if not trabalha:
            ultimo_fim, streak, streak_alvo = None, 0, None
            continue

        roll = random.random()
        if roll < PROB_FALTA:
            ausencias.append(Ausencia(str(uuid.uuid4()), fid, f["departamento"], dia.isoformat(), "falta"))
            ultimo_fim, streak, streak_alvo = None, 0, None
            continue
        if roll < PROB_FALTA + PROB_ATESTADO:
            ausencias.append(Ausencia(str(uuid.uuid4()), fid, f["departamento"], dia.isoformat(), "atestado"))
            ultimo_fim, streak, streak_alvo = None, 0, None
            continue

        turno_do_dia = turno_habitual
        if ultimo_fim is not None and random.random() < PROB_INTERJORNADA_CURTA:
            alt = escolher_turno_interjornada_curta_24x7(ultimo_fim, dia)
            if alt:
                turno_do_dia = alt
                obs_extra = f"{obs_extra};interjornada_curta" if obs_extra else "interjornada_curta"

        h_in, h_out = TURNOS_24x7[turno_do_dia]
        cruza = turno_do_dia == "noite"
        dia_batidas = batidas_2_pontos(f, dia, ritmo, turno_do_dia, h_in, h_out, cruza, obs_extra)
        batidas.extend(dia_batidas)
        if dia_batidas:
            ultimo_fim = datetime.fromisoformat(max(b.timestamp for b in dia_batidas))
        streak += 1

    return batidas, ausencias


def gerar_diurno_2t(f: dict, ritmo: str, turno_habitual: str, ferias) -> tuple[list[Batida], list[Ausencia]]:
    fid = f["id_funcionario"]
    batidas, ausencias = [], []
    streak = 0
    streak_alvo: Optional[int] = None

    for dia in iter_dias(PERIODO_INICIO, PERIODO_FIM):
        if esta_de_ferias(fid, dia, ferias):
            ausencias.append(Ausencia(str(uuid.uuid4()), fid, f["departamento"], dia.isoformat(), "ferias"))
            streak, streak_alvo = 0, None
            continue

        eh_fds = dia.weekday() >= 5
        trabalha = (random.random() < PROB_TRABALHA_FDS_HOTELARIA) if eh_fds else True
        obs_extra = ""

        if trabalha and streak >= 6:
            if streak_alvo is None and random.random() < PROB_PLANTAO_EXTRA_FDS:
                streak_alvo = random.randint(8, 13)
            if streak_alvo is not None and streak < streak_alvo:
                obs_extra = "plantao_extra"
            else:
                trabalha = False
                streak_alvo = None

        if not trabalha:
            streak, streak_alvo = 0, None
            continue

        roll = random.random()
        if roll < PROB_FALTA:
            ausencias.append(Ausencia(str(uuid.uuid4()), fid, f["departamento"], dia.isoformat(), "falta"))
            streak, streak_alvo = 0, None
            continue
        if roll < PROB_FALTA + PROB_ATESTADO:
            ausencias.append(Ausencia(str(uuid.uuid4()), fid, f["departamento"], dia.isoformat(), "atestado"))
            streak, streak_alvo = 0, None
            continue

        h_in, h_out = TURNOS_DIURNO_2T[turno_habitual]
        batidas.extend(batidas_2_pontos(f, dia, ritmo, turno_habitual, h_in, h_out, False, obs_extra))
        streak += 1

    return batidas, ausencias


def gerar_12x36(
    f: dict, ritmo: str, turno_habitual: str, grupo: str, ferias,
) -> tuple[list[Batida], list[Ausencia]]:
    """
    Escala 1 dia on / 1 dia off por grupo:
      grupo A trabalha quando (ordinal dia) % 2 == 0
      grupo B trabalha quando (ordinal dia) % 2 == 1
    """
    fid = f["id_funcionario"]
    batidas, ausencias = [], []

    for dia in iter_dias(PERIODO_INICIO, PERIODO_FIM):
        if esta_de_ferias(fid, dia, ferias):
            ausencias.append(Ausencia(str(uuid.uuid4()), fid, f["departamento"], dia.isoformat(), "ferias"))
            continue

        ordinal = dia.toordinal()
        eh_dia_de_trabalho = (ordinal % 2 == 0) if grupo == "A" else (ordinal % 2 == 1)
        if not eh_dia_de_trabalho:
            continue

        roll = random.random()
        if roll < PROB_FALTA:
            ausencias.append(Ausencia(str(uuid.uuid4()), fid, f["departamento"], dia.isoformat(), "falta"))
            continue
        if roll < PROB_FALTA + PROB_ATESTADO:
            ausencias.append(Ausencia(str(uuid.uuid4()), fid, f["departamento"], dia.isoformat(), "atestado"))
            continue

        h_in, h_out = TURNOS_12x36[turno_habitual]
        cruza = turno_habitual == "noturno"
        batidas.extend(batidas_2_pontos(f, dia, ritmo, turno_habitual, h_in, h_out, cruza))

    return batidas, ausencias

# ---------------------------------------------------------------------------
# Validacao + resumo
# ---------------------------------------------------------------------------

def validar(batidas: list[Batida], ausencias: list[Ausencia], elegiveis: list[dict]) -> None:
    ids = {f["id_funcionario"] for f in elegiveis}
    for b in batidas:
        assert b.id_funcionario in ids, f"FK orfa: {b.id_funcionario}"
    for a in ausencias:
        assert a.id_funcionario in ids
    pares_b = {(b.id_funcionario, b.data_referencia) for b in batidas}
    pares_a = {(a.id_funcionario, a.data) for a in ausencias}
    conflitos = pares_b & pares_a
    assert not conflitos, f"Conflito batida+ausencia: {list(conflitos)[:3]}"
    print("Validacoes OK")


def imprimir_resumo(batidas: list[Batida], ausencias: list[Ausencia], elegiveis: list[dict]) -> None:
    print(f"\nFuncionarios elegiveis: {len(elegiveis)}")
    print(f"Periodo: {PERIODO_INICIO} ate {PERIODO_FIM}")
    print(f"\nTotal batidas: {len(batidas):,}")
    print(f"Total ausencias: {len(ausencias):,}")

    print("\nBatidas por ritmo:")
    for r, q in sorted(Counter(b.ritmo for b in batidas).items()):
        print(f"  {r:<14} {q:>6,}")

    print("\nBatidas por departamento:")
    for d, q in sorted(Counter(b.departamento for b in batidas).items()):
        print(f"  {d:<22} {q:>6,}")

    print("\nBatidas por turno:")
    for t, q in sorted(Counter(b.turno for b in batidas).items()):
        print(f"  {t:<14} {q:>6,}")

    print("\nAusencias por tipo:")
    for t, q in sorted(Counter(a.tipo for a in ausencias).items()):
        print(f"  {t:<14} {q:>6,}")

    obs_count = Counter()
    for b in batidas:
        if b.observacao:
            for tag in b.observacao.split(";"):
                if tag.startswith("atraso"):
                    obs_count["atraso"] += 1
                else:
                    obs_count[tag] += 1
    print("\nRuidos observados (batidas):")
    for k, v in sorted(obs_count.items()):
        print(f"  {k:<22} {v:>6,}")


def escrever_csv(registros: list, caminho: Path) -> None:
    if not registros:
        print(f"AVISO: nada para escrever em {caminho}")
        return
    colunas = [f.name for f in fields(registros[0])]
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with caminho.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=colunas)
        writer.writeheader()
        for r in registros:
            writer.writerow({f.name: getattr(r, f.name) for f in fields(r)})
    print(f"CSV: {caminho} ({len(registros):,} linhas)")

# ---------------------------------------------------------------------------
# Orquestrador
# ---------------------------------------------------------------------------

def main() -> None:
    funcs = carregar_funcionarios()
    elegiveis = elegiveis_para_ponto(funcs)
    print(f"Carregados {len(funcs)} | elegiveis: {len(elegiveis)}")

    # classificar por ritmo
    por_ritmo: dict[str, list[dict]] = defaultdict(list)
    for f in elegiveis:
        por_ritmo[classificar_ritmo(f)].append(f)
    print("\nFuncionarios por ritmo:")
    for r, lst in sorted(por_ritmo.items()):
        print(f"  {r:<14} {len(lst):>4}")

    # atribuir turnos
    turnos_24x7 = atribuir_turnos_24x7(por_ritmo.get("rev_24x7", []))
    turnos_diurno = atribuir_turnos_diurno_2t(por_ritmo.get("diurno_2t", []))
    turnos_12x36 = atribuir_turnos_12x36(por_ritmo.get("rev_12x36", []))

    print("\nDistribuicao turnos 24x7:", Counter(turnos_24x7.values()))
    print("Distribuicao turnos diurno_2t:", Counter(turnos_diurno.values()))
    print("Distribuicao turnos 12x36:", Counter(t for t, _ in turnos_12x36.values()))

    # ferias
    ferias = planejar_ferias(elegiveis)
    print(f"\nFuncionarios com ferias planejadas: {len(ferias)} ({len(ferias)/len(elegiveis)*100:.1f}%)")

    batidas: list[Batida] = []
    ausencias: list[Ausencia] = []

    for f in por_ritmo.get("admin_8h", []):
        b, a = gerar_admin(f, "admin_8h", ferias)
        batidas.extend(b); ausencias.extend(a)

    for f in por_ritmo.get("rev_24x7", []):
        b, a = gerar_24x7(f, "rev_24x7", turnos_24x7[f["id_funcionario"]], ferias)
        batidas.extend(b); ausencias.extend(a)

    for f in por_ritmo.get("diurno_2t", []):
        b, a = gerar_diurno_2t(f, "diurno_2t", turnos_diurno[f["id_funcionario"]], ferias)
        batidas.extend(b); ausencias.extend(a)

    for f in por_ritmo.get("rev_12x36", []):
        turno, grupo = turnos_12x36[f["id_funcionario"]]
        b, a = gerar_12x36(f, "rev_12x36", turno, grupo, ferias)
        batidas.extend(b); ausencias.extend(a)

    batidas.sort(key=lambda x: (x.id_funcionario, x.timestamp))
    ausencias.sort(key=lambda x: (x.id_funcionario, x.data))

    validar(batidas, ausencias, elegiveis)
    imprimir_resumo(batidas, ausencias, elegiveis)
    escrever_csv(batidas, OUT_PONTO)
    escrever_csv(ausencias, OUT_AUSENCIAS)


if __name__ == "__main__":
    main()
