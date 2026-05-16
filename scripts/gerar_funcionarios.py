"""
Gerador completo — todos os 9 departamentos (~600 funcionarios)
Porta a logica do config ShadowTraffic (funcionarios.json) para Python + Faker.
Seed fixa: reprodutivel com random.seed(42) + Faker.seed(42).
"""

from __future__ import annotations

import csv
import random
import unicodedata
import uuid
from collections import Counter
from dataclasses import dataclass, field, fields
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

from faker import Faker

# ---------------------------------------------------------------------------
# Seed global
# ---------------------------------------------------------------------------

random.seed(42)
Faker.seed(42)
fake = Faker("pt_BR")

# ---------------------------------------------------------------------------
# Cohorts
# ---------------------------------------------------------------------------

COHORTS = [
    {"ano": 2020, "inicio": date(2020, 1, 1), "fim": date(2020, 12, 31), "ativo": 68, "afastado": 8,  "desligado": 24, "max_off_days": 1825},
    {"ano": 2021, "inicio": date(2021, 1, 1), "fim": date(2021, 12, 31), "ativo": 72, "afastado": 14, "desligado": 14, "max_off_days": 1460},
    {"ano": 2022, "inicio": date(2022, 1, 1), "fim": date(2022, 12, 31), "ativo": 75, "afastado": 10, "desligado": 15, "max_off_days": 1095},
    {"ano": 2023, "inicio": date(2023, 1, 1), "fim": date(2023, 12, 31), "ativo": 78, "afastado": 13, "desligado":  9, "max_off_days":  730},
    {"ano": 2024, "inicio": date(2024, 1, 1), "fim": date(2024, 12, 31), "ativo": 76, "afastado":  5, "desligado": 19, "max_off_days":  365},
    {"ano": 2025, "inicio": date(2025, 1, 1), "fim": date(2025, 12, 31), "ativo": 79, "afastado": 16, "desligado":  5, "max_off_days":  116},
]
COHORT_WEIGHTS = [100, 80, 100, 110, 120, 90]

# ---------------------------------------------------------------------------
# Posicoes — extraidas fielmente do JSON ShadowTraffic
# ---------------------------------------------------------------------------

POSICOES_TOPO = [
    {"departamento": "Assistencial",       "cargo": "Diretor Clínico",               "peso": 1, "smin": 45000, "smax": 60000},
    {"departamento": "Enfermagem",         "cargo": "Gerente de Enfermagem",          "peso": 2, "smin": 15000, "smax": 18000},
    {"departamento": "Administrativo",     "cargo": "Coordenador Administrativo",     "peso": 2, "smin": 8000,  "smax": 12000},
    {"departamento": "Faturamento",        "cargo": "Coordenador de Faturamento",     "peso": 2, "smin": 10000, "smax": 14000},
    {"departamento": "Suprimentos",        "cargo": "Coordenador de Suprimentos",     "peso": 1, "smin": 9000,  "smax": 12000},
    {"departamento": "TI",                 "cargo": "Coordenador de TI",              "peso": 1, "smin": 14000, "smax": 18000},
    {"departamento": "Engenharia_Clinica", "cargo": "Gerente de Engenharia Clínica",  "peso": 1, "smin": 18000, "smax": 22000},
    {"departamento": "Manutencao",         "cargo": "Supervisor de Manutenção",       "peso": 1, "smin": 6000,  "smax": 8500},
    {"departamento": "Hotelaria",          "cargo": "Coordenador de Hotelaria",       "peso": 1, "smin": 7000,  "smax": 9000},
]

POSICOES_MEIO = [
    {"departamento": "Assistencial",       "cargo": "Médico Coordenador",                "peso": 4, "smin": 28000, "smax": 45000},
    {"departamento": "Enfermagem",         "cargo": "Enfermeiro Coordenador",            "peso": 8, "smin": 12000, "smax": 16000},
    {"departamento": "Engenharia_Clinica", "cargo": "Coordenador de Engenharia Clínica", "peso": 1, "smin": 16000, "smax": 20000},
    {"departamento": "Hotelaria",          "cargo": "Supervisor de Hotelaria",           "peso": 2, "smin": 5000,  "smax": 7000},
]

# Ajuste aplicado: Engenheiro Clinico Sr smax = 16500 (nao 18000 do JSON)
POSICOES_BASE = [
    {"departamento": "Assistencial",       "cargo": "Médico Especialista",           "peso": 30, "smin": 18000, "smax": 35000, "dept_chefia": "Assistencial",       "nivel_chefia": "meio"},
    {"departamento": "Assistencial",       "cargo": "Médico Plantonista",            "peso": 49, "smin": 12000, "smax": 22000, "dept_chefia": "Assistencial",       "nivel_chefia": "meio"},

    {"departamento": "Enfermagem",         "cargo": "Enfermeiro Sr",                 "peso": 22, "smin": 11000, "smax": 15000, "dept_chefia": "Enfermagem",         "nivel_chefia": "meio"},
    {"departamento": "Enfermagem",         "cargo": "Enfermeiro Pl",                 "peso": 58, "smin": 7000,  "smax": 11000, "dept_chefia": "Enfermagem",         "nivel_chefia": "meio"},
    {"departamento": "Enfermagem",         "cargo": "Enfermeiro Jr",                 "peso": 70, "smin": 4500,  "smax": 7000,  "dept_chefia": "Enfermagem",         "nivel_chefia": "meio"},

    {"departamento": "Tecnico_Apoio",      "cargo": "Técnico de Enfermagem",         "peso": 120,"smin": 2200,  "smax": 3500,  "dept_chefia": "Enfermagem",         "nivel_chefia": "meio"},
    {"departamento": "Tecnico_Apoio",      "cargo": "Técnico de Laboratório",        "peso": 19, "smin": 2800,  "smax": 4500,  "dept_chefia": "Enfermagem",         "nivel_chefia": "meio"},
    {"departamento": "Tecnico_Apoio",      "cargo": "Técnico de Farmácia",           "peso": 17, "smin": 2500,  "smax": 4000,  "dept_chefia": "Enfermagem",         "nivel_chefia": "meio"},
    {"departamento": "Tecnico_Apoio",      "cargo": "Auxiliar de Farmácia",          "peso": 10, "smin": 2200,  "smax": 3200,  "dept_chefia": "Enfermagem",         "nivel_chefia": "meio"},

    {"departamento": "Administrativo",     "cargo": "Recepcionista",                 "peso": 22, "smin": 2500,  "smax": 3800,  "dept_chefia": "Administrativo",     "nivel_chefia": "topo"},
    {"departamento": "Administrativo",     "cargo": "Secretária",                    "peso": 14, "smin": 3000,  "smax": 5000,  "dept_chefia": "Administrativo",     "nivel_chefia": "topo"},
    {"departamento": "Administrativo",     "cargo": "Analista Administrativo",       "peso": 16, "smin": 4500,  "smax": 8000,  "dept_chefia": "Administrativo",     "nivel_chefia": "topo"},

    {"departamento": "Faturamento",        "cargo": "Analista de Faturamento Jr",    "peso": 14, "smin": 3500,  "smax": 5500,  "dept_chefia": "Faturamento",        "nivel_chefia": "topo"},
    {"departamento": "Faturamento",        "cargo": "Analista de Faturamento Pl",    "peso": 14, "smin": 5500,  "smax": 9000,  "dept_chefia": "Faturamento",        "nivel_chefia": "topo"},
    {"departamento": "Faturamento",        "cargo": "Analista de Faturamento Sr",    "peso":  6, "smin": 9000,  "smax": 13000, "dept_chefia": "Faturamento",        "nivel_chefia": "topo"},
    {"departamento": "Faturamento",        "cargo": "Analista de Convênios",         "peso":  6, "smin": 5000,  "smax": 9000,  "dept_chefia": "Faturamento",        "nivel_chefia": "topo"},

    {"departamento": "Suprimentos",        "cargo": "Almoxarife",                    "peso": 14, "smin": 3000,  "smax": 4500,  "dept_chefia": "Suprimentos",        "nivel_chefia": "topo"},
    {"departamento": "Suprimentos",        "cargo": "Comprador",                     "peso": 10, "smin": 4500,  "smax": 7500,  "dept_chefia": "Suprimentos",        "nivel_chefia": "topo"},
    {"departamento": "Suprimentos",        "cargo": "Analista de Suprimentos",       "peso": 11, "smin": 5000,  "smax": 9000,  "dept_chefia": "Suprimentos",        "nivel_chefia": "topo"},

    {"departamento": "TI",                 "cargo": "Analista de Sistemas Jr",       "peso":  8, "smin": 4000,  "smax": 7000,  "dept_chefia": "TI",                 "nivel_chefia": "topo"},
    {"departamento": "TI",                 "cargo": "Analista de Sistemas Pl",       "peso":  6, "smin": 7000,  "smax": 12000, "dept_chefia": "TI",                 "nivel_chefia": "topo"},
    {"departamento": "TI",                 "cargo": "Analista de Sistemas Sr",       "peso":  3, "smin": 12000, "smax": 16000, "dept_chefia": "TI",                 "nivel_chefia": "topo"},
    {"departamento": "TI",                 "cargo": "Analista de Suporte",           "peso":  6, "smin": 4000,  "smax": 7000,  "dept_chefia": "TI",                 "nivel_chefia": "topo"},

    {"departamento": "Engenharia_Clinica", "cargo": "Engenheiro Clínico Jr",         "peso":  6, "smin": 6000,  "smax": 9000,  "dept_chefia": "Engenharia_Clinica", "nivel_chefia": "meio"},
    {"departamento": "Engenharia_Clinica", "cargo": "Engenheiro Clínico Pl",         "peso":  6, "smin": 9000,  "smax": 14000, "dept_chefia": "Engenharia_Clinica", "nivel_chefia": "meio"},
    {"departamento": "Engenharia_Clinica", "cargo": "Engenheiro Clínico Sr",         "peso":  3, "smin": 14000, "smax": 16500, "dept_chefia": "Engenharia_Clinica", "nivel_chefia": "meio"},
    {"departamento": "Engenharia_Clinica", "cargo": "Técnico em Engenharia Clínica", "peso":  7, "smin": 3500,  "smax": 5500,  "dept_chefia": "Engenharia_Clinica", "nivel_chefia": "meio"},

    {"departamento": "Manutencao",         "cargo": "Técnico de Manutenção Predial", "peso":  7, "smin": 3500,  "smax": 5500,  "dept_chefia": "Manutencao",         "nivel_chefia": "topo"},
    {"departamento": "Manutencao",         "cargo": "Eletricista",                   "peso":  5, "smin": 3500,  "smax": 5000,  "dept_chefia": "Manutencao",         "nivel_chefia": "topo"},
    {"departamento": "Manutencao",         "cargo": "Técnico de Refrigeração",       "peso":  5, "smin": 3500,  "smax": 5500,  "dept_chefia": "Manutencao",         "nivel_chefia": "topo"},
    {"departamento": "Manutencao",         "cargo": "Auxiliar de Manutenção",        "peso":  6, "smin": 2200,  "smax": 3000,  "dept_chefia": "Manutencao",         "nivel_chefia": "topo"},

    {"departamento": "Hotelaria",          "cargo": "Auxiliar de Limpeza",           "peso": 14, "smin": 1800,  "smax": 2500,  "dept_chefia": "Hotelaria",          "nivel_chefia": "meio"},
    {"departamento": "Hotelaria",          "cargo": "Camareira",                     "peso":  8, "smin": 2000,  "smax": 2800,  "dept_chefia": "Hotelaria",          "nivel_chefia": "meio"},
    {"departamento": "Hotelaria",          "cargo": "Auxiliar de Lavanderia",        "peso":  5, "smin": 1800,  "smax": 2600,  "dept_chefia": "Hotelaria",          "nivel_chefia": "meio"},
]

OUTPUT_PATH = Path("~/repos/hr-analytics/data/generated/funcionarios.csv").expanduser()

# ---------------------------------------------------------------------------
# Dataclass
# ---------------------------------------------------------------------------

@dataclass
class Funcionario:
    id_funcionario:    str
    nome:              str
    sobrenome:         str
    email_corporativo: str
    cpf:               str
    departamento:      str
    cargo:             str
    nivel:             str
    salario:           float
    data_admissao:     str
    situacao:          str
    data_desligamento: Optional[str]
    id_gestor:         Optional[str]
    cidade:            str
    uf:                str
    bairro:            str
    rua:               str

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def remover_acentos(texto: str) -> str:
    normalizado = unicodedata.normalize("NFD", texto)
    return "".join(c for c in normalizado if unicodedata.category(c) != "Mn")


def sortear_cohort() -> dict:
    return random.choices(COHORTS, weights=COHORT_WEIGHTS, k=1)[0]


def data_aleatoria_no_ano(cohort: dict) -> date:
    delta = (cohort["fim"] - cohort["inicio"]).days
    return cohort["inicio"] + timedelta(days=random.randint(0, delta))


def sortear_situacao_e_desligamento(cohort: dict, data_admissao: date) -> tuple[str, Optional[str]]:
    situacoes = ["ativo", "afastado", "desligado"]
    pesos = [cohort["ativo"], cohort["afastado"], cohort["desligado"]]
    situacao = random.choices(situacoes, weights=pesos, k=1)[0]
    if situacao == "desligado":
        off_days = random.randint(30, cohort["max_off_days"])
        data_deslig = data_admissao + timedelta(days=off_days)
        return situacao, data_deslig.strftime("%Y-%m-%d")
    return situacao, None


def gerar_email(nome: str, sobrenome: str, emails_usados: set[str]) -> str:
    base_nome = remover_acentos(nome).lower().replace(" ", "")
    base_sobrenome = remover_acentos(sobrenome).lower().replace(" ", "")
    candidato = f"{base_nome}.{base_sobrenome}@hospital.exemplo.br"
    sufixo = 1
    email_final = candidato
    while email_final in emails_usados:
        email_final = f"{base_nome}.{base_sobrenome}{sufixo}@hospital.exemplo.br"
        sufixo += 1
    emails_usados.add(email_final)
    return email_final


def gerar_cpf() -> str:
    d = [random.randint(0, 9) for _ in range(11)]
    return f"{d[0]}{d[1]}{d[2]}.{d[3]}{d[4]}{d[5]}.{d[6]}{d[7]}{d[8]}-{d[9]}{d[10]}"


def novo_id() -> str:
    return str(uuid.uuid4())


def salario_uniforme(smin: float, smax: float) -> float:
    return round(random.uniform(smin, smax), 2)


def gerar_registro(
    posicao: dict,
    nivel: str,
    id_gestor: Optional[str],
    emails_usados: set[str],
) -> Funcionario:
    cohort = sortear_cohort()
    data_admissao = data_aleatoria_no_ano(cohort)
    situacao, data_desligamento = sortear_situacao_e_desligamento(cohort, data_admissao)
    nome = fake.first_name()
    sobrenome = fake.last_name()
    email = gerar_email(nome, sobrenome, emails_usados)
    return Funcionario(
        id_funcionario=novo_id(),
        nome=nome,
        sobrenome=sobrenome,
        email_corporativo=email,
        cpf=gerar_cpf(),
        departamento=posicao["departamento"],
        cargo=posicao["cargo"],
        nivel=nivel,
        salario=salario_uniforme(posicao["smin"], posicao["smax"]),
        data_admissao=data_admissao.strftime("%Y-%m-%d"),
        situacao=situacao,
        data_desligamento=data_desligamento,
        id_gestor=id_gestor,
        cidade="São Paulo",
        uf="SP",
        bairro=fake.bairro(),
        rua=fake.street_name(),
    )

# ---------------------------------------------------------------------------
# 3 passes de geracao
# ---------------------------------------------------------------------------

def pass_topo(emails_usados: set[str]) -> tuple[list[Funcionario], dict[str, list[str]]]:
    # Garantia de cobertura: 1 registro obrigatorio por departamento (9 total),
    # depois completa os 3 restantes por sorteio ponderado.
    idx: dict[str, list[str]] = {}
    registros: list[Funcionario] = []

    for posicao in POSICOES_TOPO:
        f = gerar_registro(posicao, nivel="topo", id_gestor=None, emails_usados=emails_usados)
        registros.append(f)
        idx.setdefault(posicao["departamento"], []).append(f.id_funcionario)

    pesos = [p["peso"] for p in POSICOES_TOPO]
    extras = random.choices(POSICOES_TOPO, weights=pesos, k=3)
    for posicao in extras:
        f = gerar_registro(posicao, nivel="topo", id_gestor=None, emails_usados=emails_usados)
        registros.append(f)
        idx.setdefault(posicao["departamento"], []).append(f.id_funcionario)

    return registros, idx


def pass_meio(
    emails_usados: set[str],
    idx_topo: dict[str, list[str]],
) -> tuple[list[Funcionario], dict[str, list[str]]]:
    # Garantia de cobertura: 1 registro obrigatorio por cada posicao de meio (4 total),
    # depois completa os 11 restantes por sorteio ponderado.
    idx: dict[str, list[str]] = {}
    registros: list[Funcionario] = []

    for posicao in POSICOES_MEIO:
        dept = posicao["departamento"]
        pool_topo = idx_topo.get(dept, [])
        if not pool_topo:
            raise RuntimeError(
                f"Cobertura topo ausente para departamento '{dept}' "
                f"(necessario para gestor de meio)"
            )
        id_gestor = random.choice(pool_topo)
        f = gerar_registro(posicao, nivel="meio", id_gestor=id_gestor, emails_usados=emails_usados)
        registros.append(f)
        idx.setdefault(dept, []).append(f.id_funcionario)

    pesos = [p["peso"] for p in POSICOES_MEIO]
    extras = random.choices(POSICOES_MEIO, weights=pesos, k=11)
    for posicao in extras:
        dept = posicao["departamento"]
        pool_topo = idx_topo.get(dept, [])
        if not pool_topo:
            raise RuntimeError(
                f"Cobertura topo ausente para departamento '{dept}' "
                f"(necessario para gestor de meio — pass extras)"
            )
        id_gestor = random.choice(pool_topo)
        f = gerar_registro(posicao, nivel="meio", id_gestor=id_gestor, emails_usados=emails_usados)
        registros.append(f)
        idx.setdefault(dept, []).append(f.id_funcionario)

    return registros, idx


def pass_base(
    emails_usados: set[str],
    idx_topo: dict[str, list[str]],
    idx_meio: dict[str, list[str]],
) -> list[Funcionario]:
    pesos = [p["peso"] for p in POSICOES_BASE]
    sorteadas = random.choices(POSICOES_BASE, weights=pesos, k=617)
    registros: list[Funcionario] = []
    for posicao in sorteadas:
        dept_chefia = posicao["dept_chefia"]
        nivel_chefia = posicao["nivel_chefia"]
        if nivel_chefia == "topo":
            pool = idx_topo.get(dept_chefia, [])
        else:
            pool = idx_meio.get(dept_chefia, [])
        if not pool:
            raise RuntimeError(
                f"Cobertura '{nivel_chefia}' ausente para dept_chefia='{dept_chefia}' "
                f"(necessario para cargo '{posicao['cargo']}')"
            )
        id_gestor = random.choice(pool)
        f = gerar_registro(posicao, nivel="base", id_gestor=id_gestor, emails_usados=emails_usados)
        registros.append(f)
    return registros

# ---------------------------------------------------------------------------
# Validacoes
# ---------------------------------------------------------------------------

def validar_cobertura(idx_topo: dict[str, list[str]], idx_meio: dict[str, list[str]]) -> None:
    deptos_topo_necessarios: set[str] = set()
    deptos_meio_necessarios: set[str] = set()
    for p in POSICOES_BASE:
        if p["nivel_chefia"] == "topo":
            deptos_topo_necessarios.add(p["dept_chefia"])
        else:
            deptos_meio_necessarios.add(p["dept_chefia"])
    for dept in deptos_topo_necessarios:
        if not idx_topo.get(dept):
            raise RuntimeError(f"Validacao pre-geracao: departamento '{dept}' precisa de pelo menos 1 topo")
    for dept in deptos_meio_necessarios:
        if not idx_meio.get(dept):
            raise RuntimeError(f"Validacao pre-geracao: departamento '{dept}' precisa de pelo menos 1 meio")


def validar(funcionarios: list[Funcionario]) -> None:
    ids = {f.id_funcionario for f in funcionarios}
    topos = [f for f in funcionarios if f.nivel == "topo"]
    assert all(f.id_gestor is None for f in topos), "Topo deve ter id_gestor=None"
    for f in funcionarios:
        if f.id_gestor is not None:
            assert f.id_gestor in ids, f"FK orfa: {f.id_funcionario} -> {f.id_gestor}"
            assert f.id_gestor != f.id_funcionario, "Funcionario nao pode ser gestor de si mesmo"
    print("Validacoes OK")

# ---------------------------------------------------------------------------
# Resumo
# ---------------------------------------------------------------------------

def imprimir_resumo(funcionarios: list[Funcionario]) -> None:
    print(f"\nTotal de registros: {len(funcionarios)}")

    print("\nPor departamento:")
    for dept, qtd in sorted(Counter(f.departamento for f in funcionarios).items()):
        print(f"  {dept}: {qtd}")

    print("\nPor nivel:")
    for nivel, qtd in sorted(Counter(f.nivel for f in funcionarios).items()):
        print(f"  {nivel}: {qtd}")

    print("\nPor situacao:")
    for sit, qtd in sorted(Counter(f.situacao for f in funcionarios).items()):
        print(f"  {sit}: {qtd}")

    datas = [f.data_admissao for f in funcionarios]
    print(f"\nData admissao: {min(datas)} ate {max(datas)}")

    desligamentos = [f.data_desligamento for f in funcionarios if f.data_desligamento]
    if desligamentos:
        print(f"Data desligamento: {min(desligamentos)} ate {max(desligamentos)}")

# ---------------------------------------------------------------------------
# Escrita CSV
# ---------------------------------------------------------------------------

def escrever_csv(funcionarios: list[Funcionario], caminho: Path) -> None:
    colunas = [f.name for f in fields(Funcionario)]
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with caminho.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=colunas)
        writer.writeheader()
        for func in funcionarios:
            row = {f.name: getattr(func, f.name) for f in fields(func)}
            writer.writerow(row)
    print(f"\nCSV gerado em: {caminho}")

# ---------------------------------------------------------------------------
# Orquestrador
# ---------------------------------------------------------------------------

def main() -> None:
    emails_usados: set[str] = set()

    registros_topo, idx_topo = pass_topo(emails_usados)
    registros_meio, idx_meio = pass_meio(emails_usados, idx_topo)

    validar_cobertura(idx_topo, idx_meio)

    registros_base = pass_base(emails_usados, idx_topo, idx_meio)

    funcionarios = registros_topo + registros_meio + registros_base

    validar(funcionarios)
    imprimir_resumo(funcionarios)
    escrever_csv(funcionarios, OUTPUT_PATH)


if __name__ == "__main__":
    main()
