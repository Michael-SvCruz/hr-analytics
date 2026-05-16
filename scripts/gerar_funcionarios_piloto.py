"""
Gerador piloto — Departamento Engenharia_Clinica
Porta a lógica do config ShadowTraffic (funcionarios.json) para Python + Faker.
Seed fixa: reprodutível com random.seed(42) + Faker.seed(42).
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
# Constantes
# ---------------------------------------------------------------------------

DEPARTAMENTO = "Engenharia_Clinica"

COHORTS = [
    {"ano": 2020, "inicio": date(2020, 1, 1), "fim": date(2020, 12, 31), "ativo": 68, "afastado": 8,  "desligado": 24, "max_off_days": 1825},
    {"ano": 2021, "inicio": date(2021, 1, 1), "fim": date(2021, 12, 31), "ativo": 72, "afastado": 14, "desligado": 14, "max_off_days": 1460},
    {"ano": 2022, "inicio": date(2022, 1, 1), "fim": date(2022, 12, 31), "ativo": 75, "afastado": 10, "desligado": 15, "max_off_days": 1095},
    {"ano": 2023, "inicio": date(2023, 1, 1), "fim": date(2023, 12, 31), "ativo": 78, "afastado": 13, "desligado":  9, "max_off_days":  730},
    {"ano": 2024, "inicio": date(2024, 1, 1), "fim": date(2024, 12, 31), "ativo": 76, "afastado":  5, "desligado": 19, "max_off_days":  365},
    {"ano": 2025, "inicio": date(2025, 1, 1), "fim": date(2025, 12, 31), "ativo": 79, "afastado": 16, "desligado":  5, "max_off_days":  116},
]
COHORT_WEIGHTS = [100, 80, 100, 110, 120, 90]

CARGOS_BASE = [
    {"cargo": "Engenheiro Clínico Jr",         "peso": 6, "smin": 6000,  "smax": 9000},
    {"cargo": "Engenheiro Clínico Pl",          "peso": 6, "smin": 9000,  "smax": 14000},
    {"cargo": "Engenheiro Clínico Sr",          "peso": 3, "smin": 14000, "smax": 16500},
    {"cargo": "Técnico em Engenharia Clínica",  "peso": 7, "smin": 3500,  "smax": 5500},
]

OUTPUT_PATH = Path("~/repos/hr-analytics/data/generated/funcionarios_eng_clinica.csv").expanduser()

# ---------------------------------------------------------------------------
# Dataclass
# ---------------------------------------------------------------------------

@dataclass
class Funcionario:
    id_funcionario:     str
    nome:               str
    sobrenome:          str
    email_corporativo:  str
    cpf:                str
    departamento:       str
    cargo:              str
    nivel:              str          # "topo" | "meio" | "base"
    salario:            float
    data_admissao:      str          # YYYY-MM-DD
    situacao:           str          # "ativo" | "afastado" | "desligado"
    data_desligamento:  Optional[str]
    id_gestor:          Optional[str]
    bairro:             str
    rua:                str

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
    cargo: str,
    nivel: str,
    smin: float,
    smax: float,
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
        departamento=DEPARTAMENTO,
        cargo=cargo,
        nivel=nivel,
        salario=salario_uniforme(smin, smax),
        data_admissao=data_admissao.strftime("%Y-%m-%d"),
        situacao=situacao,
        data_desligamento=data_desligamento,
        id_gestor=id_gestor,
        bairro=fake.bairro(),
        rua=fake.street_name(),
    )

# ---------------------------------------------------------------------------
# Geradores por nível (3 passes)
# ---------------------------------------------------------------------------

def gerar_topo(emails_usados: set[str]) -> Funcionario:
    return gerar_registro(
        cargo="Gerente de Engenharia Clínica",
        nivel="topo",
        smin=18000,
        smax=22000,
        id_gestor=None,
        emails_usados=emails_usados,
    )


def gerar_meio(id_gestor_topo: str, emails_usados: set[str]) -> Funcionario:
    return gerar_registro(
        cargo="Coordenador de Engenharia Clínica",
        nivel="meio",
        smin=16000,
        smax=20000,
        id_gestor=id_gestor_topo,
        emails_usados=emails_usados,
    )


def distribuir_cargos_base(total: int) -> list[dict]:
    pesos = [c["peso"] for c in CARGOS_BASE]
    return random.choices(CARGOS_BASE, weights=pesos, k=total)


def gerar_base(n: int, id_gestor_meio: str, emails_usados: set[str]) -> list[Funcionario]:
    cargos_sorteados = distribuir_cargos_base(n)
    return [
        gerar_registro(
            cargo=c["cargo"],
            nivel="base",
            smin=c["smin"],
            smax=c["smax"],
            id_gestor=id_gestor_meio,
            emails_usados=emails_usados,
        )
        for c in cargos_sorteados
    ]

# ---------------------------------------------------------------------------
# Validações
# ---------------------------------------------------------------------------

def validar(funcionarios: list[Funcionario]) -> None:
    ids = {f.id_funcionario for f in funcionarios}

    topos = [f for f in funcionarios if f.nivel == "topo"]
    assert all(f.id_gestor is None for f in topos), "Topo deve ter id_gestor=None"

    for f in funcionarios:
        if f.id_gestor is not None:
            assert f.id_gestor in ids, f"FK órfã: {f.id_funcionario} -> {f.id_gestor}"
            assert f.id_gestor != f.id_funcionario, "Funcionário não pode ser gestor de si mesmo"

    print("Validacoes OK")

# ---------------------------------------------------------------------------
# Resumo
# ---------------------------------------------------------------------------

def imprimir_resumo(funcionarios: list[Funcionario]) -> None:
    print(f"\nTotal de registros: {len(funcionarios)}")

    print("\nPor nivel:")
    for nivel, qtd in sorted(Counter(f.nivel for f in funcionarios).items()):
        print(f"  {nivel}: {qtd}")

    print("\nPor situacao:")
    for sit, qtd in sorted(Counter(f.situacao for f in funcionarios).items()):
        print(f"  {sit}: {qtd}")

    print("\nPor cargo:")
    for cargo, qtd in sorted(Counter(f.cargo for f in funcionarios).items()):
        print(f"  {cargo}: {qtd}")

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
# Orquestrador principal
# ---------------------------------------------------------------------------

def main() -> None:
    emails_usados: set[str] = set()

    topo = gerar_topo(emails_usados)
    meio = gerar_meio(id_gestor_topo=topo.id_funcionario, emails_usados=emails_usados)
    base = gerar_base(n=22, id_gestor_meio=meio.id_funcionario, emails_usados=emails_usados)

    funcionarios = [topo, meio] + base

    validar(funcionarios)
    imprimir_resumo(funcionarios)
    escrever_csv(funcionarios, OUTPUT_PATH)


if __name__ == "__main__":
    main()
