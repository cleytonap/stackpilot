# Google Calendar

**Status:** Ativa | **Auth:** OAuth 2.0 | **Categoria:** Agenda/Produtividade

## Visão geral

Integração com Google Calendar para gestão de agenda — criar, listar, atualizar e cancelar eventos.

## Autenticação

- **Tipo:** OAuth 2.0 (Google)
- **Header:** `Authorization: Bearer {access_token}`
- **Base URL:** `https://www.googleapis.com/calendar/v3`
- **Token expiration:** 1 hora (refresh automático)
- **Scopes:** `https://www.googleapis.com/auth/calendar`

### OAuth flow
1. Usuário clica em "Autorizar" na página de conexão
2. Redirecionado para Google → autoriza acesso à agenda
3. Callback troca code por tokens
4. `access_token` + `refresh_token` salvos encriptados

## Configuração no StackPilot

**Variáveis de ambiente:**
```env
GOOGLE_CLIENT_ID=            # OAuth Client ID (Google Cloud Console)
GOOGLE_CLIENT_SECRET=        # OAuth Client Secret
GOOGLE_REDIRECT_URI=https://api.stackpilot-ai.com/api/v1/oauth/google/callback
```

**No Google Cloud Console:**
1. Criar projeto em https://console.cloud.google.com
2. Ativar Google Calendar API
3. Criar credenciais OAuth 2.0 (tipo: Web application)
4. Configurar Authorized Redirect URI
5. Configurar tela de consentimento OAuth

Ver guia completo: [GOOGLE_CALENDAR_SETUP.md](../guides/GOOGLE_CALENDAR_SETUP.md)

## Capabilities

### Read (3 ações)
| Action | Descrição |
|---|---|
| `list_events` | Lista eventos com filtro por data e busca |
| `get_event` | Detalhes de um evento por ID |
| `list_calendars` | Lista calendários disponíveis |

### Create (1 ação)
| Action | Descrição |
|---|---|
| `create_event` | Cria evento (título, data/hora, local, descrição, convidados) |

### Modify (2 ações)
| Action | Descrição |
|---|---|
| `update_event` | Atualiza evento existente |
| `delete_event` | Remove evento da agenda |

## Limitações conhecidas

- Rate limit: 100 req/100s por usuário (Google quota)
- Refresh token pode ser revogado pelo usuário no Google Account
- Fuso horário segue o calendário do usuário (timezone-aware)
