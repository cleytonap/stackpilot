# Backlog

Itens identificados mas não priorizados. Mover para issues quando pronto para trabalhar.

---

## Agentes

### `required` em `get_capabilities()` para todos os agentes

**Contexto**: `to_tools()` em `base.py` lê `action_info.get("required", [])` para montar o JSON Schema das tools. Se um agente não declara `required` em `get_capabilities()`, o schema gerado tem `required: []` — todos os parâmetros ficam opcionais para o LLM mesmo que sejam obrigatórios na API.

**Situação atual**: O único agente que declara `required` em `get_capabilities()` é o `google_calendar` (na action `get_free_busy`, adicionado em 2026-05-11). Os demais dependiam do contrato morto de `get_tools()` (removido) ou simplesmente não têm `required`.

**O que fazer**: auditar `get_capabilities()` de todos os agentes e adicionar `required` nas actions que têm parâmetros obrigatórios. Prioridade: agentes com actions de escrita (create/modify/delete) onde parâmetros faltando causam erro na API.

**Agentes a verificar**: asaas, contaazul, mercadopago, pagseguro, rdstation_crm, rdstation_marketing, slack, email, google_calendar (demais actions).
