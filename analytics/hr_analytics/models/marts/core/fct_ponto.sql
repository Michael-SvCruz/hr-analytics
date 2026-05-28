-- Gold: fato transacional de batidas de ponto.
-- Grão: 1 linha por batida (entrada / saida / saida_almoco / volta_almoco).
--
-- FKs:
--   - sk_funcionario:   versão de dim_funcionario vigente em data_referencia
--   - sk_departamento:  via dim_departamento (do estado do funcionário na época)
--   - data_key:         FK para dim_data (YYYYMMDD)
--
-- O join com dim_funcionario é TEMPORAL: pega a versão cujo intervalo de validade
-- cobre data_referencia. É o padrão Kimball pra fato + SCD2.

WITH ponto AS (
    SELECT * FROM {{ ref('stg_ponto') }}
),

dim_func AS (
    SELECT * FROM {{ ref('dim_funcionario') }}
),

dim_dep AS (
    SELECT * FROM {{ ref('dim_departamento') }}
),

joined AS (
    SELECT
        p.id_batida,
        f.sk_funcionario,
        d.sk_departamento,
        CAST(strftime(p.data_referencia, '%Y%m%d') AS INTEGER) AS data_key,
        p.data_referencia,
        p.momento,
        p.tipo_batida,
        p.turno,
        p.ritmo,
        p.tem_atraso,
        p.eh_plantao_extra,
        p.eh_interjornada_curta,
        p.atraso_minutos
    FROM ponto p
    LEFT JOIN dim_func f
        ON p.id_funcionario = f.id_funcionario
       AND p.data_referencia >= CAST(f.scd_valid_from AS DATE)
       AND p.data_referencia <  COALESCE(CAST(f.scd_valid_to AS DATE), DATE '9999-12-31')
    LEFT JOIN dim_dep d
        ON p.departamento = d.nome_departamento
)

SELECT * FROM joined
