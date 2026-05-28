-- Gold: dimensão de departamento.
-- Grão: 1 linha por departamento (10 linhas).
-- Pequena, mas separada por didática — quando crescer (grupo, diretoria, etc),
-- esse é o lugar pra acomodar sem mexer no fato.
--
-- SK gerada via hash do nome — estável entre execuções e independente da ordem.

WITH departamentos AS (
    SELECT DISTINCT
        departamento AS nome_departamento
    FROM {{ ref('stg_funcionarios') }}
)

SELECT
    {{ dbt_utils.generate_surrogate_key(['nome_departamento']) }} AS sk_departamento,
    nome_departamento,
    -- agrupamento de mercado: assistencial vs apoio/back-office.
    CASE
        WHEN nome_departamento IN ('Assistencial', 'Enfermagem', 'Tecnico_Apoio', 'Engenharia_Clinica')
            THEN 'Assistencial'
        WHEN nome_departamento IN ('Administrativo', 'Faturamento', 'TI', 'Suprimentos')
            THEN 'Administrativo'
        WHEN nome_departamento IN ('Hotelaria', 'Manutencao')
            THEN 'Infraestrutura'
        ELSE 'Outros'
    END AS grupo_departamento
FROM departamentos
