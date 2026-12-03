# Email (SendGrid)

**Status:** Ativa (interna) | **Auth:** SendGrid API Key | **Categoria:** Comunicação

## Visão geral

Integração interna para envio de emails transacionais via SendGrid. Não é oferecida como integração de usuário final.

## Autenticação

- **Tipo:** API Key
- **Header:** `Authorization: Bearer {SENDGRID_API_KEY}`
- **Variável:** `SENDGRID_API_KEY` no `.env`

## Capabilities

| Action | Tipo | Descrição |
|---|---|---|
| `send_email` | create | Envia email (destinatário, assunto, corpo) |

## Notas

- Agente interno — não aparece no menu de onboarding
- Usado para emails transacionais (verificação, onboarding, notificações)
