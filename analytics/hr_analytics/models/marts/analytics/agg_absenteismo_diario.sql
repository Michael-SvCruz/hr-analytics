-- Gold (camada analytics): absenteismo diario por departamento x cargo.
-- Grao: 1 linha por (data, departamento, cargo). ~7 mil linhas.
--
-- Fonte do dashboard INTERATIVO de absenteismo. O grao diario permite filtro por
-- dia/intervalo, e a coluna cargo permite quebrar o visual por cargo quando um
-- departamento e selecionado. O mart mensal (agg_absenteismo_mensal_depto) continua
-- servindo relatorios mais grosseiros; este e o detalhe pronto pra interacao.
--
-- Mantem a mesma distincao do mart mensal: planejado (ferias) vs nao-planejado
-- (falta + atestado). horas_trab_sum guarda a SOMA de horas dos dias trabalhados,
-- pra que o consumidor calcule a media ponderada (sum / dias_trabalhados).

with base as (
    select
        j.data,
        d.nome_departamento,
        f.cargo,
        j.status_dia,
        j.tipo_ausencia,
        j.teve_ausencia,
        j.horas_trabalhadas,
        j.eh_interjornada_curta,
        j.eh_plantao_extra
    from {{ ref('fct_jornada_diaria') }} j
    join {{ ref('dim_funcionario') }} f on j.sk_funcionario = f.sk_funcionario
    join {{ ref('dim_departamento') }} d on j.sk_departamento = d.sk_departamento
)

select
    data,
    nome_departamento,
    cargo,
    count(*)                                                              as dias_total,
    sum(case when status_dia = 'trabalhado' then 1 else 0 end)            as dias_trabalhados,
    sum(case when teve_ausencia then 1 else 0 end)                        as dias_ausentes,
    sum(case when tipo_ausencia = 'ferias'   then 1 else 0 end)           as dias_ferias,
    sum(case when tipo_ausencia = 'falta'    then 1 else 0 end)           as dias_falta,
    sum(case when tipo_ausencia = 'atestado' then 1 else 0 end)           as dias_atestado,
    sum(case when tipo_ausencia in ('falta','atestado') then 1 else 0 end) as dias_nao_planejado,
    round(sum(case when status_dia = 'trabalhado' then horas_trabalhadas else 0 end), 2) as horas_trab_sum,
    sum(case when eh_interjornada_curta then 1 else 0 end)                as dias_interjornada_curta,
    sum(case when eh_plantao_extra then 1 else 0 end)                     as dias_plantao_extra
from base
group by 1, 2, 3
