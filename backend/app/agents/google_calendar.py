"""
Google Calendar Agent - Integração com Google Calendar API

Documentação oficial: https://developers.google.com/calendar/api/v3/reference

Esta implementação suporta:
- API Key (somente leitura de calendários públicos)
- Service Account (acesso a calendários compartilhados)
- OAuth2 Access Token (acesso completo - requer flow de autorização)
"""

import httpx
import json
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from .base import BaseAgent, AgentResponse


class GoogleCalendarAgent(BaseAgent):
    """
    Agent especializado na API do Google Calendar.
    
    Suporta operações de:
    - Listar eventos
    - Criar eventos
    - Atualizar eventos
    - Buscar disponibilidade
    """
    
    name = "google_calendar"
    display_name = "Google Calendar"
    description = "Gestão de calendário, eventos e compromissos"
    version = "1.0.0"
    auth_type = "oauth"
    category = "productivity"
    instructions = 'Clique em "Autorizar com Google" para conceder acesso ao seu calendário'
    docs_url = "https://developers.google.com/calendar/api/v3/reference"
    
    BASE_URL = "https://www.googleapis.com/calendar/v3"
    
    def get_capabilities(self) -> Dict[str, Any]:
        """Retorna capabilities do agente Google Calendar"""
        return {
            "actions": {
                "list_events": {
                    "category": "read",
                    "description": "Lista eventos do calendário com título, data e detalhes. Use para consultar agenda, ver compromissos e buscar eventos. Não use para verificar disponibilidade, conflitos ou encontrar janelas livres — use get_free_busy para isso.",
                    "parameters": {
                        "calendar_id": "ID do calendário (default: primary)",
                        "time_min": "Data/hora início (YYYY-MM-DD ou YYYY-MM-DDTHH:MM:SS)",
                        "time_max": "Data/hora fim",
                        "max_results": "Quantidade máxima de eventos (default: 10)",
                        "q": "Termo de busca (opcional)"
                    },
                    "returns": "Lista de eventos com título, data, local e detalhes",
                    "examples": [
                        "Quais são meus compromissos de amanhã?",
                        "Liste os eventos desta semana",
                        "Mostre minha agenda de hoje"
                    ]
                },
                "get_event": {
                    "category": "read",
                    "description": "Busca detalhes de um evento específico",
                    "parameters": {
                        "event_id": "ID do evento (obrigatório)",
                        "calendar_id": "ID do calendário (default: primary)"
                    },
                    "returns": "Dados completos do evento",
                    "examples": [
                        "Detalhes do evento X",
                        "Mostre informações da reunião"
                    ]
                },
                "create_event": {
                    "category": "create",
                    "description": "Cria um novo evento no calendário",
                    "parameters": {
                        "summary": "Título do evento (obrigatório)",
                        "start": "Data/hora de início (obrigatório)",
                        "end": "Data/hora de término (opcional, default: +1h)",
                        "description": "Descrição do evento",
                        "location": "Local do evento",
                        "attendees": "Lista de e-mails dos participantes",
                        "calendar_id": "ID do calendário (default: primary)"
                    },
                    "returns": "Evento criado com ID e link",
                    "examples": [
                        "Agende uma reunião para sexta às 14h",
                        "Crie um evento 'Almoço' amanhã às 12h",
                        "Marque uma call com o cliente para segunda às 10h"
                    ]
                },
                "update_event": {
                    "category": "modify",
                    "description": "Atualiza um evento existente",
                    "parameters": {
                        "event_id": "ID do evento (obrigatório)",
                        "summary": "Novo título",
                        "start": "Nova data/hora de início",
                        "end": "Nova data/hora de término",
                        "description": "Nova descrição",
                        "location": "Novo local"
                    },
                    "returns": "Evento atualizado",
                    "examples": [
                        "Mude a reunião para 15h",
                        "Atualize o local do evento para 'Sala 2'"
                    ]
                },
                "delete_event": {
                    "category": "delete",
                    "description": "Remove um evento do calendário",
                    "parameters": {
                        "event_id": "ID do evento (obrigatório)",
                        "calendar_id": "ID do calendário (default: primary)"
                    },
                    "returns": "Confirmação de exclusão",
                    "examples": [
                        "Cancele a reunião de amanhã",
                        "Delete o evento X"
                    ]
                },
                "list_calendars": {
                    "category": "read",
                    "description": "Lista calendários disponíveis",
                    "parameters": {},
                    "returns": "Lista de calendários com ID e nome",
                    "examples": [
                        "Quais calendários tenho?",
                        "Liste meus calendários"
                    ]
                },
                "get_free_busy": {
                    "category": "read",
                    "description": "Verifica disponibilidade em um período — retorna apenas os blocos ocupados (busy periods), sem título ou detalhes dos eventos. Use para perguntas de disponibilidade (livre/ocupado), detectar conflitos e encontrar janelas livres. Não use para listar ou detalhar eventos.",
                    "parameters": {
                        "time_min": "Data/hora início (obrigatório)",
                        "time_max": "Data/hora fim (obrigatório)",
                        "calendar_id": "ID do calendário (default: primary)"
                    },
                    "required": ["time_min", "time_max"],
                    "returns": "{ is_free: bool, busy_periods: [{start, end}] } — sem detalhes dos eventos",
                    "examples": [
                        "Tenho algum horário bloqueado amanhã de manhã?",
                        "Tem conflito na minha agenda na sexta das 10h às 12h?",
                        "Quando tenho uma janela livre de 2 horas amanhã?"
                    ]
                }
            },
            "features": [
                "Listar eventos",
                "Criar eventos",
                "Atualizar eventos",
                "Verificar disponibilidade",
                "Múltiplos calendários"
            ],
            "auth_note": "Requer OAuth2 para acesso completo a calendários pessoais"
        }
    
    def _parse_datetime(self, dt_input) -> str:
        """Converte string ou dict de data/hora para formato ISO 8601"""
        if not dt_input:
            return None
        
        # Handle dict input (LLM sometimes passes {"date": "2025-12-15"} or {"dateTime": "..."})
        if isinstance(dt_input, dict):
            dt_string = dt_input.get("dateTime") or dt_input.get("date") or dt_input.get("start") or str(dt_input)
        else:
            dt_string = str(dt_input)
        
        # Already in ISO format with timezone
        if "T" in dt_string and ("Z" in dt_string or "+" in dt_string or "-" in dt_string[-6:]):
            return dt_string
        
        # Try different formats
        formats = [
            "%Y-%m-%d %H:%M",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M",
            "%Y-%m-%d",
            "%d/%m/%Y %H:%M",
            "%d/%m/%Y",
            "%d de %B de %Y",  # Portuguese format like "15 de dezembro de 2025"
        ]
        
        for fmt in formats:
            try:
                dt = datetime.strptime(dt_string, fmt)
                # Add timezone (assuming local timezone, using -03:00 for Brazil)
                return dt.strftime("%Y-%m-%dT%H:%M:%S-03:00")
            except ValueError:
                continue
        
        # Try to extract date from natural language (simple patterns)
        import re
        # Pattern: "15 de dezembro de 2025" or similar
        pt_months = {
            'janeiro': 1, 'fevereiro': 2, 'março': 3, 'marco': 3, 'abril': 4,
            'maio': 5, 'junho': 6, 'julho': 7, 'agosto': 8,
            'setembro': 9, 'outubro': 10, 'novembro': 11, 'dezembro': 12
        }
        match = re.search(r'(\d{1,2})\s+de\s+(\w+)\s+de\s+(\d{4})', dt_string.lower())
        if match:
            day, month_name, year = match.groups()
            month = pt_months.get(month_name)
            if month:
                return f"{year}-{month:02d}-{int(day):02d}T09:00:00-03:00"
        
        # If all else fails, try to use as-is or default to today
        if re.match(r'\d{4}-\d{2}-\d{2}', dt_string):
            return f"{dt_string}T09:00:00-03:00"
        
        return dt_string
    
    def _get_headers(self, credentials: Dict[str, str]) -> Dict[str, str]:
        """Retorna headers baseado no tipo de credencial"""
        token = credentials.get("api_key") or credentials.get("access_token", "")
        
        # Check if it's a JSON (OAuth token data)
        try:
            cred_data = json.loads(token)
            token = cred_data.get("access_token", token)
        except (json.JSONDecodeError, TypeError):
            pass
        
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
    
    def _parse_token_data(self, credentials: Dict[str, str]) -> Dict[str, Any]:
        """Parse OAuth token data from credentials"""
        token = credentials.get("api_key") or credentials.get("access_token", "")
        
        try:
            return json.loads(token)
        except (json.JSONDecodeError, TypeError):
            return {"access_token": token}
    
    def is_token_expired(self, credentials: Dict[str, str]) -> bool:
        """Check if the OAuth token is expired"""
        token_data = self._parse_token_data(credentials)
        expires_at = token_data.get("expires_at")

        if not expires_at:
            return False

        try:
            expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
            # Consider expired if less than 5 minutes remaining
            return datetime.now(expiry.tzinfo) > expiry - timedelta(minutes=5)
        except:
            return False

    async def refresh_credentials(
        self,
        credentials: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Refresh the Google OAuth access token using the refresh token.

        Args:
            credentials: Dict with 'api_key' containing JSON token data

        Returns:
            Dict with new 'api_key' containing updated JSON token data, or None if refresh fails
        """
        import logging
        logger = logging.getLogger(__name__)

        token = credentials.get("api_key") or credentials.get("access_token", "")

        try:
            token_data = json.loads(token)
            refresh_token = token_data.get("refresh_token")
        except (json.JSONDecodeError, TypeError):
            logger.warning("[GoogleCalendar] Not an OAuth token or invalid JSON")
            return None

        if not refresh_token:
            logger.warning("[GoogleCalendar] No refresh_token available for refresh")
            return None

        # Import settings for OAuth credentials
        from app.core.config import settings

        if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
            logger.error("[GoogleCalendar] GOOGLE_CLIENT_ID or GOOGLE_CLIENT_SECRET not configured")
            return None

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    "https://oauth2.googleapis.com/token",
                    data={
                        "client_id": settings.GOOGLE_CLIENT_ID,
                        "client_secret": settings.GOOGLE_CLIENT_SECRET,
                        "refresh_token": refresh_token,
                        "grant_type": "refresh_token"
                    },
                    timeout=30.0
                )

                if response.status_code != 200:
                    logger.error(f"[GoogleCalendar] Token refresh failed: {response.text}")
                    return None

                new_tokens = response.json()

                # Update token data with new access token
                token_data["access_token"] = new_tokens["access_token"]
                token_data["expires_at"] = (
                    datetime.utcnow() + timedelta(seconds=new_tokens.get("expires_in", 3600))
                ).isoformat()

                # If Google returns a new refresh token (rare), update it
                if new_tokens.get("refresh_token"):
                    token_data["refresh_token"] = new_tokens["refresh_token"]

                logger.info("[GoogleCalendar] Token refreshed successfully")
                return {"api_key": json.dumps(token_data)}

        except Exception as e:
            logger.error(f"[GoogleCalendar] Error refreshing token: {str(e)}")
            return None

    async def execute_action(self, action: str, params: Dict[str, Any], credentials: Dict[str, str]) -> AgentResponse:
        """Executa uma ação do agente Google Calendar"""
        import logging
        logger = logging.getLogger(__name__)
        
        logger.info(f"[GoogleCalendar] Executing action: {action}")
        logger.info(f"[GoogleCalendar] Params: {params}")
        
        headers = self._get_headers(credentials)
        
        # Check if token might be expired
        if self.is_token_expired(credentials):
            logger.warning("[GoogleCalendar] Token appears to be expired!")
        
        try:
            async with httpx.AsyncClient() as client:
                if action == "list_events":
                    return await self._list_events(client, headers, params)
                
                elif action == "get_event":
                    return await self._get_event(client, headers, params)
                
                elif action == "create_event":
                    return await self._create_event(client, headers, params)
                
                elif action == "update_event":
                    return await self._update_event(client, headers, params)
                
                elif action == "delete_event":
                    return await self._delete_event(client, headers, params)
                
                elif action == "list_calendars":
                    return await self._list_calendars(client, headers)
                
                elif action == "get_free_busy":
                    return await self._get_free_busy(client, headers, params)
                
                else:
                    return AgentResponse(
                        success=False,
                        data=None,
                        error=f"Ação '{action}' não suportada",
                        agent_name=self.name
                    )
                    
        except httpx.HTTPError as e:
            logger.error(f"[GoogleCalendar] HTTP Error: {str(e)}")
            return AgentResponse(
                success=False,
                data=None,
                error=f"Erro de conexão com Google Calendar: {str(e)}",
                agent_name=self.name
            )
        except Exception as e:
            logger.error(f"[GoogleCalendar] Exception: {str(e)}", exc_info=True)
            return AgentResponse(
                success=False,
                data=None,
                error=f"Erro: {str(e)}",
                agent_name=self.name
            )
    
    async def _list_events(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Lista eventos do calendário"""
        calendar_id = params.get("calendar_id", "primary")
        
        # Default time range: today to 7 days ahead
        now = datetime.now()
        default_min = now.replace(hour=0, minute=0, second=0)
        default_max = now + timedelta(days=7)
        
        query_params = {
            "maxResults": params.get("max_results", 10),
            "singleEvents": "true",
            "orderBy": "startTime",
            "timeMin": self._parse_datetime(params.get("time_min")) or default_min.strftime("%Y-%m-%dT%H:%M:%S-03:00"),
            "timeMax": self._parse_datetime(params.get("time_max")) or default_max.strftime("%Y-%m-%dT%H:%M:%S-03:00")
        }
        
        if params.get("q"):
            query_params["q"] = params["q"]
        
        response = await client.get(
            f"{self.BASE_URL}/calendars/{calendar_id}/events",
            headers=headers,
            params=query_params,
            timeout=30.0
        )
        
        if response.status_code != 200:
            return self._error_response(response)
        
        data = response.json()
        events = data.get("items", [])
        
        # Simplify event data
        simplified = []
        for event in events:
            start = event.get("start", {})
            end = event.get("end", {})
            
            simplified.append({
                "id": event.get("id"),
                "summary": event.get("summary", "(Sem título)"),
                "start": start.get("dateTime", start.get("date", "")),
                "end": end.get("dateTime", end.get("date", "")),
                "location": event.get("location", ""),
                "status": event.get("status"),
                "html_link": event.get("htmlLink")
            })
        
        return AgentResponse(
            success=True,
            data={
                "calendar": calendar_id,
                "total_events": len(events),
                "events": simplified
            },
            error=None,
            agent_name=self.name
        )
    
    async def _get_event(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Busca detalhes de um evento"""
        event_id = params.get("event_id")
        calendar_id = params.get("calendar_id", "primary")
        
        if not event_id:
            return AgentResponse(
                success=False,
                data=None,
                error="ID do evento é obrigatório",
                agent_name=self.name
            )
        
        response = await client.get(
            f"{self.BASE_URL}/calendars/{calendar_id}/events/{event_id}",
            headers=headers,
            timeout=30.0
        )
        
        if response.status_code != 200:
            return self._error_response(response)
        
        return AgentResponse(
            success=True,
            data=response.json(),
            error=None,
            agent_name=self.name
        )
    
    async def _create_event(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Cria um novo evento"""
        summary = params.get("summary")
        start = params.get("start")
        
        if not summary or not start:
            return AgentResponse(
                success=False,
                data=None,
                error="Título e data de início são obrigatórios",
                agent_name=self.name
            )
        
        calendar_id = params.get("calendar_id", "primary")
        
        # Parse start time
        start_dt = self._parse_datetime(start)
        
        # Calculate end time (default: 1 hour after start)
        if params.get("end"):
            end_dt = self._parse_datetime(params["end"])
        else:
            try:
                start_obj = datetime.fromisoformat(start_dt.replace("-03:00", ""))
                end_obj = start_obj + timedelta(hours=1)
                end_dt = end_obj.strftime("%Y-%m-%dT%H:%M:%S-03:00")
            except:
                end_dt = start_dt
        
        event_body = {
            "summary": summary,
            "start": {"dateTime": start_dt, "timeZone": "America/Sao_Paulo"},
            "end": {"dateTime": end_dt, "timeZone": "America/Sao_Paulo"}
        }
        
        if params.get("description"):
            event_body["description"] = params["description"]
        
        if params.get("location"):
            event_body["location"] = params["location"]
        
        if params.get("attendees"):
            attendees = params["attendees"]
            if isinstance(attendees, str):
                attendees = [a.strip() for a in attendees.split(",")]
            event_body["attendees"] = [{"email": email} for email in attendees]
        
        response = await client.post(
            f"{self.BASE_URL}/calendars/{calendar_id}/events",
            headers=headers,
            json=event_body,
            timeout=30.0
        )
        
        if response.status_code not in [200, 201]:
            return self._error_response(response)
        
        event = response.json()
        
        return AgentResponse(
            success=True,
            data={
                "id": event.get("id"),
                "summary": event.get("summary"),
                "start": event.get("start", {}).get("dateTime"),
                "end": event.get("end", {}).get("dateTime"),
                "html_link": event.get("htmlLink"),
                "message": f"Evento '{summary}' criado com sucesso!"
            },
            error=None,
            agent_name=self.name
        )
    
    async def _update_event(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Atualiza um evento existente"""
        event_id = params.get("event_id")
        calendar_id = params.get("calendar_id", "primary")
        
        if not event_id:
            return AgentResponse(
                success=False,
                data=None,
                error="ID do evento é obrigatório",
                agent_name=self.name
            )
        
        # First, get the current event
        get_response = await client.get(
            f"{self.BASE_URL}/calendars/{calendar_id}/events/{event_id}",
            headers=headers,
            timeout=30.0
        )
        
        if get_response.status_code != 200:
            return self._error_response(get_response)
        
        event = get_response.json()
        
        # Update fields
        if params.get("summary"):
            event["summary"] = params["summary"]
        
        if params.get("start"):
            start_dt = self._parse_datetime(params["start"])
            event["start"] = {"dateTime": start_dt, "timeZone": "America/Sao_Paulo"}
        
        if params.get("end"):
            end_dt = self._parse_datetime(params["end"])
            event["end"] = {"dateTime": end_dt, "timeZone": "America/Sao_Paulo"}
        
        if params.get("description"):
            event["description"] = params["description"]
        
        if params.get("location"):
            event["location"] = params["location"]
        
        # Update event
        response = await client.put(
            f"{self.BASE_URL}/calendars/{calendar_id}/events/{event_id}",
            headers=headers,
            json=event,
            timeout=30.0
        )
        
        if response.status_code != 200:
            return self._error_response(response)
        
        updated = response.json()
        
        return AgentResponse(
            success=True,
            data={
                "id": updated.get("id"),
                "summary": updated.get("summary"),
                "start": updated.get("start", {}).get("dateTime"),
                "end": updated.get("end", {}).get("dateTime"),
                "message": "Evento atualizado com sucesso!"
            },
            error=None,
            agent_name=self.name
        )
    
    async def _delete_event(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Remove um evento"""
        event_id = params.get("event_id")
        calendar_id = params.get("calendar_id", "primary")
        
        if not event_id:
            return AgentResponse(
                success=False,
                data=None,
                error="ID do evento é obrigatório",
                agent_name=self.name
            )
        
        response = await client.delete(
            f"{self.BASE_URL}/calendars/{calendar_id}/events/{event_id}",
            headers=headers,
            timeout=30.0
        )
        
        if response.status_code not in [200, 204]:
            return self._error_response(response)
        
        return AgentResponse(
            success=True,
            data={
                "message": "Evento removido com sucesso!",
                "event_id": event_id
            },
            error=None,
            agent_name=self.name
        )
    
    async def _list_calendars(self, client: httpx.AsyncClient, headers: Dict) -> AgentResponse:
        """Lista calendários disponíveis"""
        response = await client.get(
            f"{self.BASE_URL}/users/me/calendarList",
            headers=headers,
            timeout=30.0
        )
        
        if response.status_code != 200:
            return self._error_response(response)
        
        data = response.json()
        calendars = data.get("items", [])
        
        simplified = [
            {
                "id": cal.get("id"),
                "summary": cal.get("summary"),
                "primary": cal.get("primary", False),
                "access_role": cal.get("accessRole")
            }
            for cal in calendars
        ]
        
        return AgentResponse(
            success=True,
            data={
                "total": len(calendars),
                "calendars": simplified
            },
            error=None,
            agent_name=self.name
        )
    
    async def _get_free_busy(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Verifica disponibilidade"""
        time_min = params.get("time_min")
        time_max = params.get("time_max")
        calendar_id = params.get("calendar_id", "primary")
        
        if not time_min or not time_max:
            return AgentResponse(
                success=False,
                data=None,
                error="Período de início e fim são obrigatórios",
                agent_name=self.name
            )
        
        body = {
            "timeMin": self._parse_datetime(time_min),
            "timeMax": self._parse_datetime(time_max),
            "items": [{"id": calendar_id}]
        }
        
        response = await client.post(
            f"{self.BASE_URL}/freeBusy",
            headers=headers,
            json=body,
            timeout=30.0
        )
        
        if response.status_code != 200:
            return self._error_response(response)
        
        data = response.json()
        calendars = data.get("calendars", {})
        
        busy_periods = []
        for cal_id, cal_data in calendars.items():
            for busy in cal_data.get("busy", []):
                busy_periods.append({
                    "start": busy.get("start"),
                    "end": busy.get("end")
                })
        
        is_free = len(busy_periods) == 0
        
        return AgentResponse(
            success=True,
            data={
                "period": f"{time_min} a {time_max}",
                "is_free": is_free,
                "busy_periods": busy_periods,
                "message": "Você está livre neste período!" if is_free else f"Você tem {len(busy_periods)} compromisso(s) neste período"
            },
            error=None,
            agent_name=self.name
        )
    
    def _error_response(self, response: httpx.Response) -> AgentResponse:
        """Cria resposta de erro padrão"""
        import logging
        logger = logging.getLogger(__name__)
        
        try:
            error_data = response.json()
            error_msg = error_data.get("error", {}).get("message", str(error_data))
            logger.error(f"[GoogleCalendar] API Error {response.status_code}: {error_data}")
        except:
            error_msg = f"HTTP {response.status_code}"
            logger.error(f"[GoogleCalendar] API Error {response.status_code}: {response.text[:500]}")
        
        return AgentResponse(
            success=False,
            data=None,
            error=f"Erro Google Calendar: {error_msg}",
            agent_name=self.name,
            metadata={"http_status": response.status_code},
        )

    def get_setup_message(self, link: str) -> str:
        return (
            f"Para conectar o *Google Calendar*, acesse o link abaixo:\n\n"
            f"🔗 {link}\n\n"
            f"_(Link seguro, válido por 30 min)_\n\n"
            f"Você será direcionado para autorizar o StackPilot "
            f"a acessar sua agenda Google."
        )

    def validate_credentials(self, credentials: Dict[str, str]) -> bool:
        """Valida as credenciais do Google Calendar"""
        token = credentials.get("api_key") or credentials.get("access_token", "")
        if not token:
            return False
        
        try:
            headers = self._get_headers(credentials)
            import httpx
            with httpx.Client() as client:
                response = client.get(
                    f"{self.BASE_URL}/users/me/calendarList",
                    headers=headers,
                    timeout=10.0
                )
                return response.status_code == 200
        except:
            return False
