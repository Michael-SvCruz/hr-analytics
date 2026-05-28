-- Gold: dimensão de funcionário em SCD Type 2.
-- Grão: 1 linha por versão de funcionário (a mesma id_funcionario pode aparecer
-- várias vezes, uma por janela de validade).
--
-- Lê do snapshot `snap_funcionarios`, que mantém:
--   - dbt_valid_from: quando essa versão passou a valer
--   - dbt_valid_to:   quando deixou de valer (NULL = versão atual)
--   - dbt_scd_id:     hash único da versão
--
-- A SK do fato deve apontar para `sk_funcionario` (hash de id + valid_from),
-- garantindo que cada fato fique ligado à versão correta no tempo do evento.

WITH snap AS (
    SELECT * FROM {{ ref('snap_funcionarios') }}
),

-- Marca a 1ª versão de cada funcionário pra fazer o bootstrap da janela:
-- snapshot inicial nasce com dbt_valid_from = "agora", mas eventos históricos
-- (ponto, ausência) são anteriores. Para a versão mais antiga de cada id,
-- reescrevemos scd_valid_from = data_admissao, garantindo cobertura temporal.
versionado AS (
    SELECT
        {{ dbt_utils.generate_surrogate_key(['id_funcionario', 'dbt_valid_from']) }} AS sk_funcionario,
        id_funcionario,
        nome,
        sobrenome,
        nome || ' ' || sobrenome           AS nome_completo,
        email_corporativo,
        cpf,
        departamento,
        cargo,
        nivel,
        salario,
        situacao,
        data_admissao,
        data_desligamento,
        id_gestor,
        cidade,
        uf,
        bairro,
        rua,
        CASE
            WHEN ROW_NUMBER() OVER (
                PARTITION BY id_funcionario ORDER BY dbt_valid_from
            ) = 1
            THEN CAST(data_admissao AS TIMESTAMP)
            ELSE CAST(dbt_valid_from AS TIMESTAMP)
        END                                            AS scd_valid_from,
        CAST(dbt_valid_to AS TIMESTAMP)                AS scd_valid_to,
        dbt_valid_to IS NULL                           AS eh_versao_atual
    FROM snap
)

SELECT * FROM versionado
