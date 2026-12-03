# Slack

**Status:** Ativa (interna) | **Auth:** OAuth 2.0 | **Categoria:** Comunicação interna

## Visão geral

Integração interna para enviar notificações e alertas via Slack. Não é oferecida como integração de usuário final.

## Autenticação

- **Tipo:** OAuth 2.0 (Slack Bot Token)
- **Header:** `Authorization: Bearer {bot_token}`
- **Base URL:** `https://slack.com/api`

## Capabilities

| Action | Tipo | Descrição |
|---|---|---|
| `send_message` | create | Envia mensagem para canal/usuário |
| `list_channels` | read | Lista canais disponíveis |

## Notas

- Agente interno — não aparece no menu de onboarding
- Usado para notificações do sistema (handoff, alertas)
