-- Gold: fato agregado de jornada diária.
-- Grão: 1 linha por (funcionario, dia) em que houve registro de ponto OU ausência.
--
-- Este é o fato analítico mais valioso do modelo: consolida ponto e ausência
-- numa linha por dia, pronto pra responder "quantas horas Fulano trabalhou em X?",
-- "qual o absenteísmo de Engenharia em abril?", "média de atraso por departamento?".
--
-- Métricas:
--   - qtd_batidas:       contagem de batidas no dia
--   - horas_trabalhadas: (max(momento) - min(momento)) - intervalo_almoco
--   - minutos_atraso:    max do dia (uma batida com atraso já marca o dia)
--   - eh_plantao_extra / eh_interjornada_curta: qualquer batida com flag marca o dia
--   - teve_ausencia / tipo_ausencia: vem do stg_ausencias
--   - status_dia: 'trabalhado' | 'ausente' | 'parcial' (ausência + algumas batidas)

WITH ponto_agg AS (
    SELECT
        id_funcionario,
        data_referencia                                       AS data,
        COUNT(*)                                              AS qtd_batidas,
        MIN(momento)                                          AS primeira_batida,
        MAX(momento)                                          AS ultima_batida,
        MAX(CASE WHEN tipo_batida = 'saida_almoco'  THEN momento END) AS saida_almoco,
        MAX(CASE WHEN tipo_batida = 'volta_almoco'  THEN momento END) AS volta_almoco,
        MAX(COALESCE(atraso_minutos, 0))                      AS minutos_atraso,
        BOOL_OR(eh_plantao_extra)                             AS eh_plantao_extra,
        BOOL_OR(eh_interjornada_curta)                        AS eh_interjornada_curta
    FROM {{ ref('stg_ponto') }}
    GROUP BY id_funcionario, data_referencia
),

ponto_calc AS (
    SELECT
        *,
        -- Janela bruta entre primeira e última batida do dia
        EXTRACT(EPOCH FROM (ultima_batida - primeira_batida)) / 3600.0 AS horas_janela,
        -- Intervalo de almoço, se houve as duas batidas
        CASE
            WHEN saida_almoco IS NOT NULL AND volta_almoco IS NOT NULL
                THEN EXTRACT(EPOCH FROM (volta_almoco - saida_almoco)) / 3600.0
            ELSE 0
        END                                                            AS horas_almoco
    FROM ponto_agg
),

ausencia_agg AS (
    -- stg_ausencias já é 1 linha por (funcionario, dia); só garantimos unicidade
    SELECT
        id_funcionario,
        data,
        MAX(tipo) AS tipo_ausencia
    FROM {{ ref('stg_ausencias') }}
    GROUP BY id_funcionario, data
),

universo AS (
    SELECT id_funcionario, data FROM ponto_calc
    UNION
    SELECT id_funcionario, data FROM ausencia_agg
),

joined AS (
    SELECT
        u.id_funcionario,
        u.data,
        CAST(strftime(u.data, '%Y%m%d') AS INTEGER)            AS data_key,
        COALESCE(p.qtd_batidas, 0)                             AS qtd_batidas,
        ROUND(COALESCE(p.horas_janela - p.horas_almoco, 0), 2) AS horas_trabalhadas,
        COALESCE(p.minutos_atraso, 0)                          AS minutos_atraso,
        COALESCE(p.eh_plantao_extra, FALSE)                    AS eh_plantao_extra,
        COALESCE(p.eh_interjornada_curta, FALSE)               AS eh_interjornada_curta,
        a.tipo_ausencia,
        a.tipo_ausencia IS NOT NULL                            AS teve_ausencia,
        CASE
            WHEN a.tipo_ausencia IS NOT NULL AND p.qtd_batidas IS NULL THEN 'ausente'
            WHEN a.tipo_ausencia IS NOT NULL AND p.qtd_batidas IS NOT NULL THEN 'parcial'
            ELSE 'trabalhado'
        END                                                    AS status_dia
    FROM universo u
    LEFT JOIN ponto_calc    p USING (id_funcionario, data)
    LEFT JOIN ausencia_agg  a USING (id_funcionario, data)
),

com_dims AS (
    SELECT
        j.*,
        f.sk_funcionario,
        d.sk_departamento
    FROM joined j
    LEFT JOIN {{ ref('dim_funcionario') }} f
        ON j.id_funcionario = f.id_funcionario
       AND j.data >= CAST(f.scd_valid_from AS DATE)
       AND j.data <  COALESCE(CAST(f.scd_valid_to AS DATE), DATE '9999-12-31')
    LEFT JOIN {{ ref('dim_funcionario') }} f2
        ON j.id_funcionario = f2.id_funcionario
       AND f2.eh_versao_atual  -- fallback pra pegar departamento atual
    LEFT JOIN {{ ref('dim_departamento') }} d
        ON f2.departamento = d.nome_departamento
)

SELECT
    sk_funcionario,
    sk_departamento,
    data_key,
    data,
    qtd_batidas,
    horas_trabalhadas,
    minutos_atraso,
    eh_plantao_extra,
    eh_interjornada_curta,
    teve_ausencia,
    tipo_ausencia,
    status_dia
FROM com_dims
