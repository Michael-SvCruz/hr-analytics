-- Silver: batidas de ponto tipadas, com observação decomposta em flags.
-- Grão: 1 linha por batida (entrada, saida, saida_almoco, volta_almoco).
--
-- DuckDB autodetectou `data_referencia` (DATE) e `timestamp` (TIMESTAMP).
-- A coluna `observacao` original tem formato tipo "atraso_8min;interjornada_curta".
-- Aqui ela é decomposta em flags + atraso_minutos.

WITH source AS (
    SELECT * FROM {{ source('raw', 'registros_ponto') }}
),

cleaned AS (
    SELECT
        TRIM(id_batida)        AS id_batida,
        TRIM(id_funcionario)   AS id_funcionario,
        TRIM(departamento)     AS departamento,
        TRIM(cargo)            AS cargo,
        TRIM(ritmo)            AS ritmo,
        data_referencia        AS data_referencia,
        "timestamp"            AS momento,
        TRIM(tipo_batida)      AS tipo_batida,
        TRIM(turno)            AS turno,
        TRIM(observacao)       AS observacao_raw
    FROM source
),

parsed AS (
    SELECT
        id_batida,
        id_funcionario,
        departamento,
        cargo,
        ritmo,
        data_referencia,
        momento,
        tipo_batida,
        turno,
        observacao_raw LIKE '%atraso_%'            AS tem_atraso,
        observacao_raw LIKE '%plantao_extra%'      AS eh_plantao_extra,
        observacao_raw LIKE '%interjornada_curta%' AS eh_interjornada_curta,
        TRY_CAST(
            regexp_extract(observacao_raw, 'atraso_(\d+)min', 1)
            AS INT
        )                                          AS atraso_minutos
    FROM cleaned
)

SELECT * FROM parsed
