-- Silver: cadastro de funcionários com strings limpas e tipos corretos.
-- Grão: 1 linha por funcionário.
--
-- Notas sobre tipagem (DuckDB autodetectou):
-- - data_admissao, data_desligamento → DATE
-- - salario → DOUBLE (refinado aqui para DECIMAL(10,2))
-- - id_gestor pode vir vazio para nível topo → tratamos como NULL

WITH source AS (
    SELECT * FROM {{ source('raw', 'funcionarios') }}
),

cleaned AS (
    SELECT
        TRIM(id_funcionario)             AS id_funcionario,
        TRIM(nome)                       AS nome,
        TRIM(sobrenome)                  AS sobrenome,
        LOWER(TRIM(email_corporativo))   AS email_corporativo,
        TRIM(cpf)                        AS cpf,
        TRIM(departamento)               AS departamento,
        TRIM(cargo)                      AS cargo,
        TRIM(nivel)                      AS nivel,
        CAST(salario AS DECIMAL(10, 2))  AS salario,
        data_admissao                    AS data_admissao,
        TRIM(situacao)                   AS situacao,
        data_desligamento                AS data_desligamento,
        NULLIF(TRIM(id_gestor), '')      AS id_gestor,
        TRIM(cidade)                     AS cidade,
        TRIM(uf)                         AS uf,
        TRIM(bairro)                     AS bairro,
        TRIM(rua)                        AS rua
    FROM source
)

SELECT * FROM cleaned
