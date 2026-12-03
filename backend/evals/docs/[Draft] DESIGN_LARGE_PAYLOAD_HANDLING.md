# Design: Large Payload Handling (Pagination & Export)

# Status: Draft --> TO BE IMPLEMENTED!

## Problem Statement

O sistema permite que o usuário solicite listas de entidades (ex: "Liste meus clientes", "Quais as cobranças em aberto?"). Em casos reais, o banco de dados (ou a integração, como Asaas) pode retornar dezenas ou centenas de registros. Como a interface principal é o WhatsApp, injetar um payload muito grande no contexto do LLM causa dois problemas graves:

1. **UX Pobre:** O usuário recebe uma mensagem gigantesca no WhatsApp, difícil de ler, obrigando-o a rolar a tela longamente e quebrando o fluxo de uma conversa natural.
2. **Degradação do LLM:** Payload grande exaure a janela de contexto, aumenta custos (tokens consumidos), gera enorme latência no tempo de processamento e eleva drasticamente o risco de alucinações ou respostas formatadas pela metade.

### Fluxo atual (Problema a resolver)

```text
User: "Lista meus clientes"
  │
  ▼
LLM chama `list_customers()`
  │
  ▼
Tool executa query na API/DB e retorna 100 clientes (JSON gigante)
  │
  ▼
LLM consome milhares de tokens e tenta formatar 100 clientes em Markdown
  │
  ▼
Usuário recebe um textão absurdo, ou pior, a mensagem é cortada pelo canal.
```

---

## Alternativas Consideradas

### 1. Paginação Conversacional Estrita
Apenas retornar os `N` primeiros resultados para a tela e perguntar ao usuário: "Quer os próximos?".
* **Pros:** Componente 100% nativo do WhatsApp e conversacional; economiza uso de tokens.
* **Contras:** A experiência é muito frustrante se o usuário simplesmente precisa da base completa para consulta ou para trabalhar no computador. O estado do `cursor/offset` mantido via LLM se torna frágil caso o usuário mude de assunto.

### 2. Exportação Rica Obrigatória (PDF / Planilha)
Ao se deparar com uma lista, o LLM não responde texto; ele gera um arquivo e anexa na mensagem.
* **Pros:** Excelente para contabilidade e trabalho no desktop. Reduz os tokens drasticamente se gerado fora do motor principal do LLM.
* **Contras:** Quebra o fluxo imediatista. Muitas vezes o usuário só quer dar uma espiada rápida nos 2 ou 3 primeiros para consultar algo sem baixar um anexo PDF.

### 3. Magic Web View (Link Autenticado)
O LLM manda um link "Mágica": *"Encontrei 100 registros. Clique aqui para ver e interagir na web"*.
* **Pros:** UX visual suprema (permite ordenação, buscas dinâmicas visuais).
* **Contras:** Custo maior de desenvolvimento frontend. Quebra do contexto de app de mensagem (fricção para abrir browser, requer login ou magic link assinado com risco de encaminhamento acidental).

### 4. Forced Refinement via Tool/Guard
Se a tool busca > 10 itens, ela "crasha" intencionalmente e manda o LLM pedir detalhes: *"Encontrei mais de 100! Qual status de cliente você procura?"*.
* **Pros:** Custo e complexidade próximas de zero.
* **Contras:** Zero amostra informacional; o usuário precisa ficar "adivinhando" filtros adequados.

---

## Solução Adotada: Hybrid Truncation + Export Request

A solução adotada consolida as vantagens da opção 1 e 2 criando um modelo híbrido com controle direto sobre a abstração das tools. O limitador do LLM Context atuará de forma transparente.

1. **Truncamento Server-side Limitado (App Level):** As tools de listagem (ex: `asaas_list_customers`) injetarão no LLM obrigatoriamente um payload contendo no máximo `MAX_PREVIEW_ITEMS` resumos.
2. **Metadados de Enriquecimento:** A tool não retorna o array em root nivelado, mas em um objeto enriquecido que inclui metadados (`total_count`, `has_more`) e `system_instructions`.
   *Exemplo:* 
   ```json
   {
      "items": [... 5 itens resumidos ...],
      "metadata": { "total_count": 87, "showed": 5, "has_more": true },
      "instruction": "Aviso de Sistema: Notifique o usuário que você resumiu e listou 5 de 87 resultados. Pergunte a ele abertamente se ele deseja filtrar por nome/status OU se deseja que você gere a planilha / exportação total do conteúdo dos 87."
   }
   ```
3. **Decisão Delegada do LLM:** O LLM reage naturalmente a este metadado extra entregando ao usuário uma mensagem compacta e apresentando opções claras. *"Encontrei 87 clientes. Aqui vão os 5 primeiros (...). Posso filtrar os status deles ou, se quiser, elaborar um CSV para você baixar. Qual prefere?"*
4. **Tool de Exportação Sob Demanda:** Caso o usuário opte por baixar, uma nova tool de utilidade será acionada (ex: `generate_csv_report`).

---

## Principais Decisões de Design

### D1: Limite Rígido Imutável (MAX_PREVIEW_ITEMS = 5 a 10)
**Decisão:** Tools nunca retornarão mais de um número fixo de itens para a abstração e payload final do LLM context.
**Justificativa:** Essa quantidade é a ideal para leitura em uma tela única de smartphone, suficiente para validação, e com impacto marginal em latência e custo por token.

### D2: Uso de system_instructions inline no Response
**Decisão:** Embutir instruções transacionais ("Diga ao usuário que há mais resultados") diretamente na premissa da resposta funcional e não apenas no Prompts global (`SOUL.md`).
**Justificativa:** O modelo entende de modo estrito diretrizes acopladas as respostas da tool sem misturar as intenções, evitando alucinações (como "Listei apenas 5 porque os outros não importam").

### D3: Tools de Export Data Agnosíticas
**Decisão:** Desenvolver reports / CSV exporters baseadas na "pergunta" do LLM (query/parametros da tool) que possam fazer o fetch do raw data original e gerar upload.
**Justificativa:** Quando a tool `generate_csv_report` for chamada, o orquestrador buscará a fonte de dados (Asaas/Internal DB) com os parâmetros do offset livre na abstração server-side e fará o envio de mídia em `document_type` usando as pipelines atuais do `conversation_manager.py`.

---

## Impacto nos Componentes

### Arquivos a modificar

| Arquivo | Mudança |
|---------|---------|
| `app/agents/*_agent.py` | Para todas as chamadas `list_*` introduzir lógicas de limite, paginação, wrap de JSON em `items`/`metadata` e introdução temporal da `instruction`. |
| `app/orchestrator/tool_executor.py` | Implementar `ActionGuard` generalista para *todos tipos `list`* que truncará preventivamente caso uma tool específica esqueça de incluir limites, forçando um fail safe. |
| `app/tools/export_utilities.py` (Novo) | Lógicas de montagem de DataFrame > CSV e integração com envio temporário. |
| `app/channels/conversation_manager.py` | Incluir features e tratamentos para dispatch de mídia nativamente para o provedor Gupshup/WABA API caso o usuário peça export em documento. |
| `app/prompts/SOUL.md` | Refinamento da regra "Presentation / Lista" sinalizando como apresentar retornos truncados. |

---

## Riscos e Mitigações

| Risco | Impacto | Mitigação |
|-------|---------|-----------|
| Vazamento OOM na Geração do CSV | Um cliente que possui 3 milhões de cobranças esgota a RAM do POD/Server ao solicitar um report gerado sob-demanda em memória pela Tool. | Limitar tools de "Export Tool" a query maxima baseada no limite do cliente (ex: Max 10.000 rows, ou restrição por date_range de apenas um trimestre). Usar generators / paginated stream (boto3 upload/multipart stream). |
| Retenção de PII nos temporários | Arquivos de export salvos em disco persistirem de forma indevida com dados sensíveis de clientes. | Salvação no S3 com *Lifecycle Rules* agressivas (TTL: expire em 4h) + Geração de URL pre-assinada de validade curta. Não salvar dados em FileSystem local da VM (`/tmp/` efêmero da function apenas). |
| Limitações Media do Canal Whatsapp | Arquivos passam de 100MB e a WABA Media API rejeita a mensagem. | Export tool valida payload e envia mensagem custom se passar de > 50MB (pedindo refinamento "Seu relatório tem mais de 50MB, tente filtrar pelo último ano apenas"). |

---

## Estratégia de Testes

### Unit Tests
| Teste | Descrição |
|------|-----------|
| `test_list_tool_returns_truncated_payload` | Mockar DB retornando lista extensa; garantir o formato de envelope do JSON com `items (max:5)`, `metadata.total_count=100`, `metadata.has_more=true`. |
| `test_fallback_truncation_guard` | Fazer a ToolExecutor submeter fake payloads maliciosos com 150 objetos e testar se a própria executor.py atua truncando e incluindo meta-tags dinamicamente. |

### Integration / Eval Tests (Suites jsonl)
| Teste | Descrição |
|------|-----------|
| `test_list_generates_pagination_flow` | Iniciar conversação com "Quais todos meus recebimentos?". Prompt check eval verifica a frase de retorno se propõe envio do download após preview limitante. |
| `test_export_tool_file_cleanup` | Executar o fluxo da "export_csv_report", checar retornos de link PreSigned valido, avançar clock temporal teste em Mock e provar que link morre corretamente (segurança do cliente). |
