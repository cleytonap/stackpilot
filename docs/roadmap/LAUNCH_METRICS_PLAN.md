# StackPilot — Plano de Métricas para Lançamento Beta

**Versão:** 1.1
**Data:** Março 2026
**Contexto:** Lançamento da primeira versão gratuita do produto para validação com usuários reais.

---

## Objetivo desta fase

O objetivo do lançamento Beta não é crescer — é **aprender**.

Queremos responder a três perguntas fundamentais antes da próxima iteração:

1. As pessoas que descobrem o StackPilot têm interesse real em testar o produto?
2. Quem testa consegue ativar e usar o StackPilot de forma independente?
3. Quem ativa volta a usar o produto nos dias seguintes?

As métricas abaixo foram escolhidas para responder exatamente essas perguntas, com o mínimo de complexidade operacional.

---

## O Funil do StackPilot

O produto pode ser descoberto por múltiplos canais — site, Instagram, LinkedIn, indicação direta — mas o uso acontece inteiramente pelo WhatsApp. O funil une essas duas realidades.

```
[CANAIS DE AQUISIÇÃO]
  Site · Instagram · LinkedIn · Indicação
        ↓
[INTERESSE]        Clicou em um link para testar no WhatsApp
        ↓
[CONTATO]          Enviou a primeira mensagem no WhatsApp
        ↓
[ONBOARDING]       Completou o cadastro (nome, e-mail, empresa)
        ↓
[INTEGRAÇÃO]       Conectou pelo menos uma conta (ex: Asaas, Mercado Pago)
        ↓
[ATIVAÇÃO]         Realizou a primeira consulta ou ação financeira com sucesso
        ↓
[RETENÇÃO]         Retornou ao produto nos dias seguintes
```

Cada etapa tem uma taxa de conversão. O objetivo do Beta é **entender onde o funil vaza** — onde os usuários desistem e por quê — segmentado por canal de origem sempre que possível.

---

## Rastreamento de Origem — Como diferenciar canais

Uma das perguntas mais importantes nesta fase é: **qual canal traz os usuários mais qualificados?**

O desafio é que o StackPilot usa o WhatsApp como produto — e usuários que vêm do Instagram ou de uma indicação direta podem entrar no WhatsApp sem jamais visitar o site. Isso significa que ferramentas de analytics web (como GA4) não capturam essa parte do funil.

A solução é usar **links de rastreamento únicos por canal**, combinados com uma mensagem pré-preenchida que identifica a origem:

| Canal | Link | Mensagem pré-preenchida |
|---|---|---|
| Site | `wa.me/55...?text=Vim+pelo+site` | "Vim pelo site" |
| Instagram | `wa.me/55...?text=Vim+pelo+Instagram` | "Vim pelo Instagram" |
| LinkedIn | `wa.me/55...?text=Vim+pelo+LinkedIn` | "Vim pelo LinkedIn" |
| Indicação | `wa.me/55...?text=Fui+indicado` | "Fui indicado" |

Quando o usuário envia essa primeira mensagem, o backend captura a origem e a armazena no perfil do contato. A partir daí, é possível segmentar todo o funil por canal: quem ativa mais, quem retém melhor, qual campanha tem melhor ROI.

> **Para campanhas pagas** (Instagram Ads, Meta Ads): usar links rastreáveis com parâmetros UTM no redirecionamento antes do WhatsApp, para integrar com o GA4 e medir o custo por contato adquirido.

---

## Métricas por Etapa

### 1. Aquisição — *"Quantas pessoas chegam ao produto, e de onde?"*

| Métrica | Descrição | Meta indicativa |
|---|---|---|
| Visitantes únicos no site | Total de pessoas que acessaram o site no período | — |
| Alcance por canal | Impressões/alcance em cada rede social no período | — |
| Origem do tráfego | % de visitas por canal (orgânico, redes sociais, direto, etc.) | — |
| Taxa de rejeição (site) | % que saíram sem interagir com nenhum elemento | < 60% |

**Ferramenta:** Google Analytics 4 (GA4) ou PostHog para o site; métricas nativas de cada rede social (Instagram Insights, LinkedIn Analytics)

---

### 2. Conversão — *"Quantos demonstraram intenção real?"*

| Métrica | Descrição | Meta indicativa |
|---|---|---|
| Cliques no link do WhatsApp | Total de cliques em todos os canais combinados | — |
| CTR por canal | % de cliques em relação ao alcance em cada canal | — |
| Canal com maior CTR | Qual canal converte melhor interesse em ação | — |

**Ferramenta:** GA4 Events (para o site) + métricas nativas de cada rede social
**Onde medir:** Rastreamento de cliques nos links por canal

> **Importante:** O clique no link do WhatsApp é apenas *intenção* — o usuário ainda pode desistir antes de enviar a primeira mensagem. A etapa seguinte mede quem de fato agiu.

---

### 3. Primeiro Contato — *"Quantos de fato abriram o chat?"*

| Métrica | Descrição | Meta indicativa |
|---|---|---|
| Novos contatos no WhatsApp | Total de números que enviaram a primeira mensagem | — |
| Contatos por canal de origem | Quantos vieram do site, Instagram, LinkedIn, indicação | — |
| Taxa clique → contato | % de cliques que resultaram em uma mensagem enviada | — |

**Ferramenta:** Logs do backend (tabela de contatos com campo de origem)
**Onde medir:** Backend — criação de novo contato, com origem capturada da mensagem inicial

---

### 4. Onboarding — *"Quantos concluíram o cadastro?"*

O onboarding acontece inteiramente pelo WhatsApp: o bot coleta nome, e-mail e empresa do usuário em uma conversa guiada.

| Métrica | Descrição | Meta indicativa |
|---|---|---|
| Taxa de conclusão do onboarding | % de novos contatos que chegaram ao fim do cadastro | > 70% |
| Etapa de maior abandono | Em qual pergunta (nome / e-mail / empresa) os usuários desistem mais | — |
| Tempo médio de onboarding | Tempo do primeiro "Olá" até o cadastro completo | < 5 min |
| Onboardings por canal | Qual canal traz usuários que mais completam o cadastro | — |

**Ferramenta:** Logs do backend
**Onde medir:** Backend — data/hora de conclusão do onboarding registrada no perfil do usuário

---

### 5. Primeira Integração — *"Quantos conectaram uma conta?"*

Esta é a etapa crítica de setup: o usuário precisa conectar ao menos uma conta financeira (Asaas, Mercado Pago, etc.) para que o produto seja útil.

| Métrica | Descrição | Meta indicativa |
|---|---|---|
| Taxa de integração | % de usuários com onboarding completo que ativaram ao menos 1 integração | > 60% |
| Integração mais popular | Qual conta é conectada com mais frequência | — |
| Tempo até a primeira integração | Quanto tempo depois do onboarding o usuário conecta a primeira conta | — |
| Taxa de abandono no link de conexão | Usuários que receberam o link mas não chegaram a inserir a chave de API | — |

**Ferramenta:** Logs do backend (tabela de credenciais)
**Onde medir:** Backend — criação de credencial com status ativo

---

### 6. Ativação — *"Quantos obtiveram valor real?"*

A ativação acontece quando o usuário realiza a primeira ação financeira com sucesso — por exemplo, consultar o saldo, listar cobranças ou criar uma cobrança. Este é o **momento "Aha!"** do produto.

| Métrica | Descrição | Meta indicativa |
|---|---|---|
| Taxa de ativação | % de usuários integrados que completaram ao menos 1 ação com sucesso | > 80% |
| Ação mais realizada | Qual consulta ou comando é executado com mais frequência | — |
| Taxa de erro por ação | % de tentativas que resultam em falha (ex: API indisponível, dados incorretos) | < 10% |
| Tempo até a ativação | Dias entre o cadastro e a primeira ação financeira bem-sucedida | < 1 dia |

**Ferramenta:** Logs do backend (auditoria de execução de ferramentas ativa)
**Onde medir:** Backend — execução de ação com status de sucesso, vinculada ao usuário

---

### 7. Retenção — *"Quantos voltam?"*

A retenção mede se o produto criou um hábito. Em produtos de produtividade como o StackPilot, a retenção D7 é o indicador mais importante para avaliar se há valor real percebido.

| Métrica | Descrição | Meta indicativa |
|---|---|---|
| Retenção D1 | % dos usuários ativados que voltaram no dia seguinte | > 40% |
| Retenção D7 | % dos usuários ativados que voltaram dentro de 7 dias | > 25% |
| Retenção D30 | % dos usuários ativados que voltaram dentro de 30 dias | > 15% |
| Sessões por usuário ativo | Quantidade média de conversas por semana | — |
| Usuários ativos semanais (WAU) | Total de usuários únicos que interagiram na semana | — |

**Ferramenta:** Logs do backend (análise de coortes por data de primeiro contato)
**Onde medir:** Backend — agrupamento de atividade por semana de ativação

---

## North Star Metric

> **Usuários que realizaram ao menos uma ação financeira com sucesso na semana.**

Esta métrica sintetiza toda a jornada: o usuário chegou, configurou o produto, e está usando ativamente. É o indicador que melhor representa valor entregue e que deve guiar as decisões de produto nas próximas iterações.

---

## Feedback Qualitativo

Números dizem *o quê*, mas não dizem *por quê*. Para complementar as métricas, o assistente solicitará feedback diretamente na conversa após completar tarefas relevantes (ex: após criar uma cobrança ou gerar um relatório financeiro).

| Mecanismo | Descrição |
|---|---|
| Pergunta pós-tarefa | Bot pergunta espontaneamente: *"Essa experiência foi útil? Tem algo que poderia melhorar?"* |
| Nota de satisfação (1-5) | Usuário pode avaliar a interação com um número simples |
| Registro de feedback | Comentários são salvos e revisados semanalmente pela equipe |

---

## Ferramentas Recomendadas

| Camada | Ferramenta | Função | Custo |
|---|---|---|---|
| Site | **PostHog** | Pageviews, cliques, sessões, eventos de conversão | Grátis (até 1M eventos/mês) |
| Site (alternativa) | **Google Analytics 4** | Tráfego e origem de visitantes | Grátis |
| Redes Sociais | **Métricas nativas** (Instagram Insights, LinkedIn Analytics) | Alcance e engajamento por campanha | Grátis |
| Produto | **Metabase** | Dashboard interno conectado ao banco de dados do backend | Grátis (self-hosted) |
| Erros | **Sentry** | Monitoramento de bugs em produção | Já configurado |

---

## O Que Medir Primeiro — Prioridades

Para não tentar medir tudo ao mesmo tempo, o foco inicial deve ser o funil de ativação completo, segmentado por canal:

```
[canal de origem]  →  1ª mensagem  →  Onboarding  →  Integração  →  1ª ação  →  Retorno D7
```

Com esse funil instrumentado, já é possível identificar o maior ponto de perda **e o canal que traz os melhores usuários**, permitindo alocar esforço de marketing com mais precisão na próxima iteração.

---

## Decisões que os Dados Vão Responder

Ao fim do período de Beta, as métricas coletadas devem permitir responder:

- **Continuar:** O produto gera valor suficiente. Escalar aquisição.
- **Ajustar:** Usuários ativam, mas não retêm. Revisar experiência pós-ativação.
- **Simplificar:** Taxa de onboarding baixa. Reduzir fricção no cadastro.
- **Redirecionar esforço:** Um canal traz usuários muito mais engajados que outros. Focar nele.
- **Pivotar:** Demanda real é diferente do esperado. Reavaliar posicionamento.

---

## Apêndice Técnico — Requisitos de Implementação no Backend

> *Esta seção é destinada à equipe de produto e engenharia.*

Para que as métricas acima sejam consultáveis de forma simples no Metabase, duas pequenas adaptações no backend são necessárias:

1. **Campo `onboarding_completed_at`** — Registrar a data/hora exata em que o onboarding foi concluído no perfil do usuário. Hoje o sistema registra o estado do onboarding dentro de um campo de dados estruturados (JSON), o que torna consultas de data mais trabalhosas. Um campo dedicado simplifica significativamente os relatórios.

2. **Campo `signup_source`** — Registrar a origem do contato (ex: `"site"`, `"instagram"`, `"linkedin"`, `"indicacao"`) no momento do primeiro contato, com base na mensagem inicial enviada. Este campo é o que permite segmentar todo o funil por canal de aquisição.

Ambas as adaptações são de baixa complexidade e alta relevância para a fase de análise.

---

*Documento interno — StackPilot © 2026*
