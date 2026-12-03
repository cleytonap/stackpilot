"""Utilitários de confirmação compartilhados entre ConfirmationService e ToolExecutor."""

_CONFIRMATION_TOKENS = {
    "sim", "yes", "s", "y", "ok", "confirmo", "confirmar",
    "pode", "pode sim", "vai", "bora", "manda", "faz",
    "👍", "✅", "1",
}


def _is_confirmation(message: str) -> bool:
    """Return True if the message is an explicit user confirmation token."""
    return message.strip().lower() in _CONFIRMATION_TOKENS
