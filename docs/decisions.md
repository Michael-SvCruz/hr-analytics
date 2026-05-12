# Decisões de Projeto

> Log cronológico de decisões. Cada entrada: data + decisão + motivo.

---

## 2026-05-12 — Inicialização

- **Repo independente** em `~/repos/hr-analytics`, fora do `agentspec`.
  - *Motivo:* manter framework e projeto separados; AgentSpec usado como plugin global.
- **Nome:** `hr-analytics` (padrão de mercado, inglês curto).
- **Stack:** indefinida — começamos com Faker e decidimos depois.
- **Primeiro agente:** `faker-specialist` (criado no AgentSpec) para gerar bases sintéticas.

## 2026-05-12 — Escopo inicial

- Duas bases:
  1. **Contratações** — cadastro de funcionários.
  2. **Registros de ponto** — batidas diárias.
- Bases adicionais e perguntas analíticas virão ao longo do projeto.
