-- Silver: ausências tipadas (falta, atestado, férias).
-- Grão: 1 linha por funcionário/dia ausente.
--
-- DuckDB autodetectou `data` como DATE.

WITH source AS (
    SELECT * FROM {{ source('raw', 'ausencias') }}
),

cleaned AS (
    SELECT
        TRIM(id_ausencia)    AS id_ausencia,
        TRIM(id_funcionario) AS id_funcionario,
        TRIM(departamento)   AS departamento,
        data                 AS data,
        TRIM(tipo)           AS tipo
    FROM source
)

SELECT * FROM cleaned
