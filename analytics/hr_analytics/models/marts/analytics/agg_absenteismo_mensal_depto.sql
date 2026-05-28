-- Gold (camada analytics): mart agregado de absenteísmo.
-- Grão: 1 linha por (mês, departamento). ~10 deptos × 6 meses = ~60 linhas.
--
-- Mart de relatório: o dashboard de absenteísmo consome DESTE model, não do
-- fato cru. Aqui a definição das métricas fica versionada, testada e documentada
-- num único lugar — é a prática de mercado (BI lê agregado, não fato).
--
-- Distinção central (People Analytics): separa absenteísmo PLANEJADO (férias)
-- do NÃO-PLANEJADO (falta + atestado). O KPI de gestão é o não-planejado;
-- misturar férias infla a taxa e tira o significado do indicador.

WITH base AS (
    SELECT
        j.*,
        strftime(j.data, '%Y-%m')                  AS ano_mes,
        d.nome_departamento,
        d.grupo_departamento
    FROM {{ ref('fct_jornada_diaria') }} j
    JOIN {{ ref('dim_departamento') }} d
        ON j.sk_departamento = d.sk_departamento
),

agregado AS (
    SELECT
        ano_mes,
        sk_departamento,
        nome_departamento,
        grupo_departamento,

        COUNT(*)                                                    AS dias_total,
        SUM(CASE WHEN status_dia = 'trabalhado' THEN 1 ELSE 0 END) AS dias_trabalhados,
        SUM(CASE WHEN teve_ausencia            THEN 1 ELSE 0 END)  AS dias_ausentes,

        -- Composição das ausências
        SUM(CASE WHEN tipo_ausencia = 'ferias'   THEN 1 ELSE 0 END) AS dias_ferias,
        SUM(CASE WHEN tipo_ausencia = 'falta'    THEN 1 ELSE 0 END) AS dias_falta,
        SUM(CASE WHEN tipo_ausencia = 'atestado' THEN 1 ELSE 0 END) AS dias_atestado,
        SUM(CASE WHEN tipo_ausencia IN ('falta','atestado') THEN 1 ELSE 0 END) AS dias_nao_planejado,

        -- Jornada
        ROUND(AVG(CASE WHEN status_dia = 'trabalhado' THEN horas_trabalhadas END), 2) AS horas_med,
        SUM(CASE WHEN minutos_atraso > 0 THEN 1 ELSE 0 END)                           AS dias_com_atraso,
        ROUND(AVG(CASE WHEN minutos_atraso > 0 THEN minutos_atraso END), 1)           AS minutos_atraso_med,

        -- Eventos de saúde ocupacional / compliance
        SUM(CASE WHEN eh_plantao_extra      THEN 1 ELSE 0 END) AS dias_plantao_extra,
        SUM(CASE WHEN eh_interjornada_curta THEN 1 ELSE 0 END) AS dias_interjornada_curta
    FROM base
    GROUP BY ano_mes, sk_departamento, nome_departamento, grupo_departamento
)

SELECT
    *,
    ROUND(100.0 * dias_ausentes      / dias_total, 2) AS taxa_absenteismo_total,
    ROUND(100.0 * dias_nao_planejado / dias_total, 2) AS taxa_nao_planejado,
    ROUND(100.0 * dias_ferias        / dias_total, 2) AS taxa_ferias
FROM agregado
ORDER BY ano_mes, taxa_nao_planejado DESC
