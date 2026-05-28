-- Snapshot SCD Type 2 do cadastro de funcionários.
-- Captura mudanças em atributos que importam para análise de RH:
-- cargo, nivel, departamento, salario, situacao.
--
-- Estratégia `check`: compara os valores de check_cols a cada run; se mudaram,
-- fecha a linha anterior (dbt_valid_to = updated_at) e abre uma nova.
-- Como o stg_funcionarios não tem coluna de updated_at, o dbt usa o timestamp
-- da execução do snapshot.

{% snapshot snap_funcionarios %}

{{
    config(
      target_schema='snapshots',
      unique_key='id_funcionario',
      strategy='check',
      check_cols=['cargo', 'nivel', 'departamento', 'salario', 'situacao', 'data_desligamento']
    )
}}

SELECT
    id_funcionario,
    nome,
    sobrenome,
    email_corporativo,
    cpf,
    departamento,
    cargo,
    nivel,
    salario,
    data_admissao,
    situacao,
    data_desligamento,
    id_gestor,
    cidade,
    uf,
    bairro,
    rua
FROM {{ ref('stg_funcionarios') }}

{% endsnapshot %}
