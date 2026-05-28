-- Gold: fato transacional de ausências.
-- Grão: 1 linha por funcionário/dia ausente (falta, atestado, ferias).
--
-- Join temporal com dim_funcionario pela mesma lógica de fct_ponto.

WITH ausencia AS (
    SELECT * FROM {{ ref('stg_ausencias') }}
),

dim_func AS (
    SELECT * FROM {{ ref('dim_funcionario') }}
),

dim_dep AS (
    SELECT * FROM {{ ref('dim_departamento') }}
),

joined AS (
    SELECT
        a.id_ausencia,
        f.sk_funcionario,
        d.sk_departamento,
        CAST(strftime(a.data, '%Y%m%d') AS INTEGER) AS data_key,
        a.data                                       AS data_ausencia,
        a.tipo                                       AS tipo_ausencia,
        1                                            AS qtd_dias_ausentes
    FROM ausencia a
    LEFT JOIN dim_func f
        ON a.id_funcionario = f.id_funcionario
       AND a.data >= CAST(f.scd_valid_from AS DATE)
       AND a.data <  COALESCE(CAST(f.scd_valid_to AS DATE), DATE '9999-12-31')
    LEFT JOIN dim_dep d
        ON a.departamento = d.nome_departamento
)

SELECT * FROM joined
