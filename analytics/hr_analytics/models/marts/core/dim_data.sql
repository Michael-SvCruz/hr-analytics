-- Gold: dimensão de calendário (role-playing dimension).
-- Grão: 1 linha por dia.
-- Range: 2020-01-01 a 2027-12-31 (cobre histórico de admissões + futuro próximo).
--
-- `data_key` é a chave de negócio em formato YYYYMMDD (INT) — padrão Kimball:
-- legível, ordenável, e funciona como FK natural em fatos sem precisar de JOIN
-- só para descobrir o dia da semana.

WITH calendario AS (
    SELECT
        CAST(range AS DATE) AS data
    FROM range(DATE '2020-01-01', DATE '2028-01-01', INTERVAL 1 DAY)
)

SELECT
    CAST(strftime(data, '%Y%m%d') AS INTEGER) AS data_key,
    data,
    EXTRACT(YEAR     FROM data)               AS ano,
    EXTRACT(QUARTER  FROM data)               AS trimestre,
    EXTRACT(MONTH    FROM data)               AS mes,
    strftime(data, '%B')                      AS mes_nome,
    EXTRACT(DAY      FROM data)               AS dia,
    EXTRACT(DOW      FROM data)               AS dia_semana_num,  -- 0=domingo
    strftime(data, '%A')                      AS dia_semana_nome,
    EXTRACT(WEEK     FROM data)               AS semana_ano,
    CASE
        WHEN EXTRACT(DOW FROM data) IN (0, 6) THEN TRUE
        ELSE FALSE
    END                                       AS eh_fim_semana,
    -- placeholder pra feriados; preencher quando carregarmos seed de feriados BR
    FALSE                                     AS eh_feriado
FROM calendario
