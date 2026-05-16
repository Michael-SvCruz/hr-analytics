"""
Gerador piloto — Registros de Ponto / Departamento Engenharia_Clinica
Periodo: 2025-11-01 a 2026-04-30 (6 meses corridos).

Regras:
- Topo + meio: administrativo 8h seg-sex (4 batidas: 08:00, 12:00, 13:00, 17:00).
- Base (operacional): turnos fixos manha (06-14), tarde (14-22), noite (22-06),
  cobertura 24x7. FDS com escala reduzida (~50%).
- Ruidos: atraso, falta, atestado, ferias (bloco 30d), esquecimento de batida,
  sequencia >7 dias seguidos (ate 13), interjornada 5-9h.

Saidas:
- data/generated/registros_ponto_eng_clinica.csv (batidas)
- data/generated/ausencias_eng_clinica.csv (falta/atestado/ferias por dia)

Seed fixa: random.seed(42) + Faker.seed(42) para reprodutibilidade.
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
# Constantes
# ---------------------------------------------------------------------------

PERIODO_INICIO = date(2025, 11, 1)
PERIODO_FIM = date(2026, 4, 30)

FUNCIONARIOS_CSV = Path("~/repos/hr-analytics/data/generated/funcionarios_eng_clinica.csv").expanduser()
OUT_PONTO = Path("~/repos/hr-analytics/data/generated/registros_ponto_eng_clinica.csv").expanduser()
OUT_AUSENCIAS = Path("~/repos/hr-analytics/data/generated/ausencias_eng_clinica.csv").expanduser()

# Janelas dos turnos: (hora_entrada, hora_saida_almoco, hora_volta_almoco, hora_saida)
# Operacionais: 8h corridas, 2 batidas. Adm: 9h com almoco, 4 batidas.
ADM_BATIDAS = (time(8, 0), time(12, 0), time(13, 0), time(17, 0))

TURNOS_OP = {
    "manha": (time(6, 0), time(14, 0)),
    "tarde": (time(14, 0), time(22, 0)),
    "noite": (time(22, 0), time(6, 0)),  # cruza meia-noite
}

# Probabilidades de ruido
PROB_ATRASO = 0.10
PROB_FALTA = 0.02
PROB_ATESTADO = 0.01
PROB_ESQUECIMENTO = 0.005
PROB_PLANTAO_EXTRA_FDS = 0.03   # pega FDS que deveria folgar -> alonga streak
PROB_INTERJORNADA_CURTA = 0.02  # troca de turno gera interjornada 5-9h

# FDS: chance de cada operacional trabalhar (escala reduzida)
PROB_TRABALHA_FDS = 0.50

# Ferias: 1 funcionario/mes em bloco de 30 dias = 6 no periodo
FERIAS_POR_MES = 1

# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass
class Batida:
    id_batida: str
    id_funcionario: str
    data_referencia: str   # YYYY-MM-DD (dia da escala)
    timestamp: str         # YYYY-MM-DD HH:MM:SS (momento real da batida)
    tipo_batida: str       # entrada | saida_almoco | volta_almoco | saida
    turno: str             # administrativo | manha | tarde | noite
    observacao: str        # "" | atraso_Xmin | interjornada_curta | plantao_extra

@dataclass
class Ausencia:
    id_ausencia: str
    id_funcionario: str
    data: str
    tipo: str              # falta | atestado | ferias

# ---------------------------------------------------------------------------
# Carregar funcionarios
# ---------------------------------------------------------------------------

def carregar_funcionarios() -> list[dict]:
    with FUNCIONARIOS_CSV.open(encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        return list(reader)


def elegiveis_para_ponto(funcionarios: list[dict]) -> list[dict]:
    out = []
    for f in funcionarios:
        if f["situacao"] != "ativo":
            continue
        if date.fromisoformat(f["data_admissao"]) > PERIODO_INICIO:
            continue
        out.append(f)
    return out

# ---------------------------------------------------------------------------
# Atribuicao de turno (operacionais)
# ---------------------------------------------------------------------------

def atribuir_turnos(operacionais: list[dict]) -> dict[str, str]:
    """Round-robin embaralhado: distribui manha/tarde/noite equilibradamente."""
    ordem = ["manha", "tarde", "noite"]
    embaralhado = operacionais[:]
    random.shuffle(embaralhado)
    return {f["id_funcionario"]: ordem[i % 3] for i, f in enumerate(embaralhado)}

# ---------------------------------------------------------------------------
# Planejamento de ferias
# ---------------------------------------------------------------------------

def planejar_ferias(elegiveis: list[dict]) -> dict[str, tuple[date, date]]:
    """1 funcionario por mes do periodo entra em ferias de 30 dias."""
    ferias = {}
    pool = [f["id_funcionario"] for f in elegiveis]
    random.shuffle(pool)

    cursor = PERIODO_INICIO.replace(day=1)
    enquanto_pool = iter(pool)
    while cursor <= PERIODO_FIM:
        for _ in range(FERIAS_POR_MES):
            try:
                fid = next(enquanto_pool)
            except StopIteration:
                return ferias
            # ferias comecam em dia aleatorio do mes
            ult_dia_mes = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
            dia_inicio = random.randint(1, min(15, ult_dia_mes.day))
            inicio = cursor.replace(day=dia_inicio)
            fim = inicio + timedelta(days=29)  # 30 dias inclusivos
            ferias[fid] = (inicio, fim)
        # proximo mes
        prox = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
        cursor = prox

    return ferias

# ---------------------------------------------------------------------------
# Geracao de batidas
# ---------------------------------------------------------------------------

def jitter_minutos(base: time, atraso: int = 0, ruido_max: int = 3) -> time:
    """Aplica jitter de +/- ruido_max minutos + atraso explicito."""
    delta = random.randint(-ruido_max, ruido_max) + atraso
    dt = datetime.combine(date(2000, 1, 1), base) + timedelta(minutes=delta)
    return dt.time()


def batidas_administrativo(funcionario_id: str, dia: date) -> list[Batida]:
    atraso = random.randint(5, 15) if random.random() < PROB_ATRASO else 0
    horas = list(ADM_BATIDAS)
    if atraso:
        horas[0] = jitter_minutos(horas[0], atraso=atraso, ruido_max=2)
    else:
        horas[0] = jitter_minutos(horas[0])
    horas[1] = jitter_minutos(horas[1])
    horas[2] = jitter_minutos(horas[2])
    horas[3] = jitter_minutos(horas[3])

    tipos = ["entrada", "saida_almoco", "volta_almoco", "saida"]
    obs_entrada = f"atraso_{atraso}min" if atraso else ""

    batidas = []
    for tipo, h in zip(tipos, horas):
        observ = obs_entrada if tipo == "entrada" else ""
        batidas.append(
            Batida(
                id_batida=str(uuid.uuid4()),
                id_funcionario=funcionario_id,
                data_referencia=dia.isoformat(),
                timestamp=f"{dia.isoformat()} {h.strftime('%H:%M:%S')}",
                tipo_batida=tipo,
                turno="administrativo",
                observacao=observ,
            )
        )

    # esquecimento: ~0.5% remove 1 batida aleatoria (nao a entrada)
    if random.random() < PROB_ESQUECIMENTO and len(batidas) > 1:
        idx = random.randint(1, len(batidas) - 1)
        batidas.pop(idx)

    return batidas


def batidas_operacional(
    funcionario_id: str,
    dia: date,
    turno: str,
    observ_extra: str = "",
) -> list[Batida]:
    hora_in, hora_out = TURNOS_OP[turno]
    atraso = random.randint(5, 15) if random.random() < PROB_ATRASO else 0

    entrada_t = jitter_minutos(hora_in, atraso=atraso, ruido_max=2)
    saida_t = jitter_minutos(hora_out, ruido_max=4)

    # timestamp da entrada e sempre no dia de referencia
    ts_entrada = datetime.combine(dia, entrada_t)

    # turno noite: saida cai no dia seguinte
    if turno == "noite":
        ts_saida = datetime.combine(dia + timedelta(days=1), saida_t)
    else:
        ts_saida = datetime.combine(dia, saida_t)

    obs_in = f"atraso_{atraso}min" if atraso else ""
    if observ_extra:
        obs_in = f"{obs_in};{observ_extra}" if obs_in else observ_extra

    batidas = [
        Batida(
            id_batida=str(uuid.uuid4()),
            id_funcionario=funcionario_id,
            data_referencia=dia.isoformat(),
            timestamp=ts_entrada.strftime("%Y-%m-%d %H:%M:%S"),
            tipo_batida="entrada",
            turno=turno,
            observacao=obs_in,
        ),
        Batida(
            id_batida=str(uuid.uuid4()),
            id_funcionario=funcionario_id,
            data_referencia=dia.isoformat(),
            timestamp=ts_saida.strftime("%Y-%m-%d %H:%M:%S"),
            tipo_batida="saida",
            turno=turno,
            observacao=observ_extra if observ_extra else "",
        ),
    ]

    # esquecimento
    if random.random() < PROB_ESQUECIMENTO:
        batidas.pop(random.randint(0, 1))

    return batidas

# ---------------------------------------------------------------------------
# Iteracao dia a dia
# ---------------------------------------------------------------------------

def iter_dias(inicio: date, fim: date):
    cursor = inicio
    while cursor <= fim:
        yield cursor
        cursor += timedelta(days=1)


def esta_de_ferias(fid: str, dia: date, ferias: dict[str, tuple[date, date]]) -> bool:
    janela = ferias.get(fid)
    if not janela:
        return False
    inicio, fim = janela
    return inicio <= dia <= fim

# ---------------------------------------------------------------------------
# Geracao principal por funcionario
# ---------------------------------------------------------------------------

def gerar_para_administrativo(
    funcionario: dict,
    ferias: dict[str, tuple[date, date]],
) -> tuple[list[Batida], list[Ausencia]]:
    fid = funcionario["id_funcionario"]
    batidas: list[Batida] = []
    ausencias: list[Ausencia] = []

    for dia in iter_dias(PERIODO_INICIO, PERIODO_FIM):
        # adm nao trabalha em FDS
        if dia.weekday() >= 5:
            continue

        if esta_de_ferias(fid, dia, ferias):
            ausencias.append(Ausencia(str(uuid.uuid4()), fid, dia.isoformat(), "ferias"))
            continue

        roll = random.random()
        if roll < PROB_FALTA:
            ausencias.append(Ausencia(str(uuid.uuid4()), fid, dia.isoformat(), "falta"))
            continue
        if roll < PROB_FALTA + PROB_ATESTADO:
            ausencias.append(Ausencia(str(uuid.uuid4()), fid, dia.isoformat(), "atestado"))
            continue

        batidas.extend(batidas_administrativo(fid, dia))

    return batidas, ausencias


def gerar_para_operacional(
    funcionario: dict,
    turno_habitual: str,
    ferias: dict[str, tuple[date, date]],
) -> tuple[list[Batida], list[Ausencia]]:
    fid = funcionario["id_funcionario"]
    batidas: list[Batida] = []
    ausencias: list[Ausencia] = []

    # rastrear ultimo timestamp de saida -> calcular interjornada
    ultimo_fim_jornada: Optional[datetime] = None
    streak_dias = 0
    streak_alvo: Optional[int] = None  # quando ativo, forca trabalhar ate atingir

    for dia in iter_dias(PERIODO_INICIO, PERIODO_FIM):
        if esta_de_ferias(fid, dia, ferias):
            ausencias.append(Ausencia(str(uuid.uuid4()), fid, dia.isoformat(), "ferias"))
            ultimo_fim_jornada = None
            streak_dias = 0
            streak_alvo = None
            continue

        eh_fds = dia.weekday() >= 5
        obs_extra = ""

        # decisao base de trabalhar
        if eh_fds:
            trabalha = random.random() < PROB_TRABALHA_FDS
        else:
            trabalha = True

        # forca descanso semanal: streak >= 6 -> folga, exceto se "streak_alvo"
        # foi acionado (ruido raro de plantao prolongado, ate 13 dias).
        if trabalha and streak_dias >= 6:
            if streak_alvo is None and random.random() < PROB_PLANTAO_EXTRA_FDS:
                # ativa plantao prolongado: trabalha ate atingir alvo entre 8 e 13
                streak_alvo = random.randint(8, 13)

            if streak_alvo is not None and streak_dias < streak_alvo:
                obs_extra = "plantao_extra"
            else:
                trabalha = False
                streak_alvo = None

        if not trabalha:
            # folga (sem registro em ausencias — folga nao e ausencia)
            ultimo_fim_jornada = None
            streak_dias = 0
            streak_alvo = None
            continue

        # ruidos de ausencia
        roll = random.random()
        if roll < PROB_FALTA:
            ausencias.append(Ausencia(str(uuid.uuid4()), fid, dia.isoformat(), "falta"))
            ultimo_fim_jornada = None
            streak_dias = 0
            streak_alvo = None
            continue
        if roll < PROB_FALTA + PROB_ATESTADO:
            ausencias.append(Ausencia(str(uuid.uuid4()), fid, dia.isoformat(), "atestado"))
            ultimo_fim_jornada = None
            streak_dias = 0
            streak_alvo = None
            continue

        # interjornada curta: pega turno diferente do habitual
        turno_do_dia = turno_habitual
        if (
            ultimo_fim_jornada is not None
            and random.random() < PROB_INTERJORNADA_CURTA
        ):
            # escolher turno que cria interjornada 5-9h apos ultimo_fim_jornada
            candidato = escolher_turno_interjornada_curta(ultimo_fim_jornada, dia)
            if candidato:
                turno_do_dia = candidato
                obs_extra = f"{obs_extra};interjornada_curta" if obs_extra else "interjornada_curta"

        dia_batidas = batidas_operacional(fid, dia, turno_do_dia, observ_extra=obs_extra)
        batidas.extend(dia_batidas)

        # atualizar estado para proxima iteracao
        if dia_batidas:
            ult = max(dia_batidas, key=lambda b: b.timestamp)
            ultimo_fim_jornada = datetime.fromisoformat(ult.timestamp)
        streak_dias += 1

    return batidas, ausencias


def escolher_turno_interjornada_curta(
    ultimo_fim: datetime,
    dia_atual: date,
) -> Optional[str]:
    """Retorna turno tal que (entrada_proxima - ultimo_fim) esteja entre 5h e 9h."""
    candidatos = []
    for nome, (hora_in, _) in TURNOS_OP.items():
        entrada = datetime.combine(dia_atual, hora_in)
        gap = (entrada - ultimo_fim).total_seconds() / 3600
        if 5 <= gap < 9:
            candidatos.append(nome)
    return random.choice(candidatos) if candidatos else None

# ---------------------------------------------------------------------------
# Validacoes
# ---------------------------------------------------------------------------

def validar(
    batidas: list[Batida],
    ausencias: list[Ausencia],
    elegiveis: list[dict],
) -> None:
    ids_validos = {f["id_funcionario"] for f in elegiveis}
    for b in batidas:
        assert b.id_funcionario in ids_validos, f"FK orfa: {b.id_funcionario}"
        assert b.tipo_batida in {"entrada", "saida_almoco", "volta_almoco", "saida"}
    for a in ausencias:
        assert a.id_funcionario in ids_validos
        assert a.tipo in {"falta", "atestado", "ferias"}

    # nao ha batida + ausencia no mesmo dia
    pares_batida = {(b.id_funcionario, b.data_referencia) for b in batidas}
    pares_ausencia = {(a.id_funcionario, a.data) for a in ausencias}
    conflito = pares_batida & pares_ausencia
    assert not conflito, f"Conflito batida+ausencia: {list(conflito)[:3]}"

    print("Validacoes OK")

# ---------------------------------------------------------------------------
# Resumo
# ---------------------------------------------------------------------------

def imprimir_resumo(
    batidas: list[Batida],
    ausencias: list[Ausencia],
    elegiveis: list[dict],
) -> None:
    print(f"\nFuncionarios elegiveis: {len(elegiveis)}")
    print(f"Periodo: {PERIODO_INICIO} ate {PERIODO_FIM}")

    print(f"\nTotal de batidas: {len(batidas)}")
    print("Por turno:")
    for t, q in sorted(Counter(b.turno for b in batidas).items()):
        print(f"  {t}: {q}")
    print("Por tipo:")
    for t, q in sorted(Counter(b.tipo_batida for b in batidas).items()):
        print(f"  {t}: {q}")

    obs_count = Counter()
    for b in batidas:
        if b.observacao:
            for tag in b.observacao.split(";"):
                if tag.startswith("atraso"):
                    obs_count["atraso"] += 1
                else:
                    obs_count[tag] += 1
    print("Observacoes (batidas):")
    for k, v in sorted(obs_count.items()):
        print(f"  {k}: {v}")

    print(f"\nTotal de ausencias: {len(ausencias)}")
    print("Por tipo:")
    for t, q in sorted(Counter(a.tipo for a in ausencias).items()):
        print(f"  {t}: {q}")

    # checar streaks > 7
    por_func_dias = defaultdict(set)
    for b in batidas:
        por_func_dias[b.id_funcionario].add(b.data_referencia)

    max_streaks = []
    for fid, dias in por_func_dias.items():
        ordenados = sorted(date.fromisoformat(d) for d in dias)
        streak = 1
        maior = 1
        for i in range(1, len(ordenados)):
            if (ordenados[i] - ordenados[i - 1]).days == 1:
                streak += 1
                maior = max(maior, streak)
            else:
                streak = 1
        max_streaks.append(maior)
    print(f"\nMaior streak de dias seguidos (por funcionario):")
    print(f"  min={min(max_streaks)} max={max(max_streaks)} media={sum(max_streaks)/len(max_streaks):.1f}")

# ---------------------------------------------------------------------------
# Escrita CSV
# ---------------------------------------------------------------------------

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
    print(f"CSV gerado: {caminho} ({len(registros)} linhas)")

# ---------------------------------------------------------------------------
# Orquestrador
# ---------------------------------------------------------------------------

def main() -> None:
    funcionarios = carregar_funcionarios()
    elegiveis = elegiveis_para_ponto(funcionarios)
    print(f"Carregados {len(funcionarios)} funcionarios; elegiveis: {len(elegiveis)}")

    admin = [f for f in elegiveis if f["nivel"] in ("topo", "meio")]
    operacionais = [f for f in elegiveis if f["nivel"] == "base"]

    turnos = atribuir_turnos(operacionais)
    print(f"Distribuicao de turnos (operacionais): {Counter(turnos.values())}")

    ferias = planejar_ferias(elegiveis)
    print(f"Funcionarios com ferias no periodo: {len(ferias)}")

    todas_batidas: list[Batida] = []
    todas_ausencias: list[Ausencia] = []

    for f in admin:
        b, a = gerar_para_administrativo(f, ferias)
        todas_batidas.extend(b)
        todas_ausencias.extend(a)

    for f in operacionais:
        b, a = gerar_para_operacional(f, turnos[f["id_funcionario"]], ferias)
        todas_batidas.extend(b)
        todas_ausencias.extend(a)

    # ordena por funcionario + timestamp para legibilidade
    todas_batidas.sort(key=lambda x: (x.id_funcionario, x.timestamp))
    todas_ausencias.sort(key=lambda x: (x.id_funcionario, x.data))

    validar(todas_batidas, todas_ausencias, elegiveis)
    imprimir_resumo(todas_batidas, todas_ausencias, elegiveis)
    escrever_csv(todas_batidas, OUT_PONTO)
    escrever_csv(todas_ausencias, OUT_AUSENCIAS)


if __name__ == "__main__":
    main()
