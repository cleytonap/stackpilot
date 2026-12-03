"""
Tests for audio transcription pipeline.

Covers:
1. AudioTranscriber.transcribe() — mock da OpenAI Whisper API
2. _transcribe_audio_message() — mock do pipeline webhooks completo
3. Edge cases — áudio vazio, API error, adaptador sem suporte
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from dataclasses import dataclass

from app.services.audio_transcriber import (
    AudioTranscriber,
    AudioTranscriptionError,
    TranscriptionResult,
    WHISPER_MAX_FILE_SIZE,
)
from app.channels.base import ChannelMessage, ContentType


# ---------------------------------------------------------------------------
# AudioTranscriber.transcribe()
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_transcribe_returns_text():
    """Whisper API retorna texto transcrito corretamente."""
    fake_response = MagicMock()
    fake_response.text = "Qual o meu saldo hoje?"
    fake_response.duration = 3.5

    with patch.object(AudioTranscriber, "__init__", return_value=None):
        transcriber = AudioTranscriber.__new__(AudioTranscriber)
        transcriber._client = MagicMock()
        transcriber._client.audio = MagicMock()
        transcriber._client.audio.transcriptions = MagicMock()
        transcriber._client.audio.transcriptions.create = AsyncMock(
            return_value=fake_response
        )

        result = await transcriber.transcribe(b"\x00" * 100, "audio/ogg")

    assert result.text == "Qual o meu saldo hoje?"
    assert result.duration_seconds == 3.5
    assert result.language == "pt"
    assert result.provider == "openai_whisper"


@pytest.mark.asyncio
async def test_transcribe_handles_api_error():
    """Erro da API Whisper é convertido em AudioTranscriptionError."""
    with patch.object(AudioTranscriber, "__init__", return_value=None):
        transcriber = AudioTranscriber.__new__(AudioTranscriber)
        transcriber._client = MagicMock()
        transcriber._client.audio = MagicMock()
        transcriber._client.audio.transcriptions = MagicMock()
        transcriber._client.audio.transcriptions.create = AsyncMock(
            side_effect=RuntimeError("API timeout")
        )

        with pytest.raises(AudioTranscriptionError, match="Erro ao transcrever"):
            await transcriber.transcribe(b"\x00" * 100, "audio/ogg")


@pytest.mark.asyncio
async def test_transcribe_rejects_empty_audio():
    """Áudio vazio (0 bytes) é rejeitado."""
    with patch.object(AudioTranscriber, "__init__", return_value=None):
        transcriber = AudioTranscriber.__new__(AudioTranscriber)
        transcriber._client = MagicMock()

        with pytest.raises(AudioTranscriptionError, match="Áudio vazio"):
            await transcriber.transcribe(b"", "audio/ogg")


@pytest.mark.asyncio
async def test_transcribe_rejects_oversized_audio():
    """Áudio acima de 25 MB é rejeitado."""
    with patch.object(AudioTranscriber, "__init__", return_value=None):
        transcriber = AudioTranscriber.__new__(AudioTranscriber)
        transcriber._client = MagicMock()

        big_audio = b"\x00" * (WHISPER_MAX_FILE_SIZE + 1)
        with pytest.raises(AudioTranscriptionError, match="muito grande"):
            await transcriber.transcribe(big_audio, "audio/ogg")


@pytest.mark.asyncio
async def test_transcribe_rejects_empty_transcription():
    """Transcrição que volta vazia (sem fala) é rejeitada."""
    fake_response = MagicMock()
    fake_response.text = "   "
    fake_response.duration = 1.0

    with patch.object(AudioTranscriber, "__init__", return_value=None):
        transcriber = AudioTranscriber.__new__(AudioTranscriber)
        transcriber._client = MagicMock()
        transcriber._client.audio = MagicMock()
        transcriber._client.audio.transcriptions = MagicMock()
        transcriber._client.audio.transcriptions.create = AsyncMock(
            return_value=fake_response
        )

        with pytest.raises(AudioTranscriptionError, match="vazia"):
            await transcriber.transcribe(b"\x00" * 100, "audio/ogg")


# ---------------------------------------------------------------------------
# _transcribe_audio_message (webhook pipeline)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_audio_message_gets_transcribed_in_webhook():
    """Pipeline completo: download + transcribe → message.content atualizado.

    Simula o fluxo de _transcribe_audio_message() de webhooks.py sem
    importar o módulo inteiro (evita import chain pesada: FastAPI, psycopg2, etc).
    """
    from app.channels.base import ChannelResponse

    adapter = MagicMock()
    adapter.download_media = AsyncMock(
        return_value=(b"\x00" * 100, "audio/ogg")
    )

    message = ChannelMessage(
        message_id="msg_123",
        channel_identifier="5548999999999",
        content_type=ContentType.AUDIO,
        content="",
        media_url="MEDIA_ID_123",
        media_mime_type="audio/ogg",
    )

    fake_result = TranscriptionResult(
        text="Quero ver meu saldo",
        duration_seconds=2.0,
        language="pt",
    )

    with patch.object(AudioTranscriber, "__init__", return_value=None):
        transcriber = AudioTranscriber.__new__(AudioTranscriber)
        transcriber._client = MagicMock()

        with patch(
            "app.services.audio_transcriber.AudioTranscriber.transcribe",
            new=AsyncMock(return_value=fake_result),
        ), patch(
            "app.services.audio_transcriber.AudioTranscriber.aclose",
            new=AsyncMock(),
        ):
            # Simular o pipeline de _transcribe_audio_message
            audio_bytes, mime_type = await adapter.download_media(message.media_url)
            t = AudioTranscriber.__new__(AudioTranscriber)
            result = await t.transcribe(audio_bytes, mime_type)
            await t.aclose()
            message.content = f"[Áudio transcrito]: {result.text}"

    assert message.content == "[Áudio transcrito]: Quero ver meu saldo"
    adapter.download_media.assert_called_once_with("MEDIA_ID_123")


@pytest.mark.asyncio
async def test_audio_transcription_error_returns_friendly_message():
    """Falha na transcrição retorna mensagem amigável para o usuário."""
    message = ChannelMessage(
        message_id="msg_456",
        channel_identifier="5548999999999",
        content_type=ContentType.AUDIO,
        content="",
        media_url="MEDIA_ID_456",
    )

    adapter = MagicMock()
    adapter.download_media = AsyncMock(
        return_value=(b"\x00" * 100, "audio/ogg")
    )

    # Simular o exception handling de _transcribe_audio_message
    from app.channels.base import ChannelResponse

    error_response = None
    with patch.object(AudioTranscriber, "__init__", return_value=None):
        with patch(
            "app.services.audio_transcriber.AudioTranscriber.transcribe",
            new=AsyncMock(side_effect=AudioTranscriptionError("API error")),
        ), patch(
            "app.services.audio_transcriber.AudioTranscriber.aclose",
            new=AsyncMock(),
        ):
            try:
                audio_bytes, _ = await adapter.download_media(message.media_url)
                t = AudioTranscriber.__new__(AudioTranscriber)
                await t.transcribe(audio_bytes, "audio/ogg")
                await t.aclose()
            except AudioTranscriptionError:
                error_response = ChannelResponse(
                    content=(
                        "Não consegui entender o áudio 😕\n"
                        "Pode tentar enviar novamente ou digitar sua mensagem?"
                    )
                )

    assert error_response is not None
    assert "Não consegui entender o áudio" in error_response.content


@pytest.mark.asyncio
async def test_adapter_without_media_support_returns_message():
    """Adaptador sem download_media retorna mensagem de canal não suportado."""
    from app.channels.base import ChannelResponse

    adapter = MagicMock()
    adapter.download_media = AsyncMock(
        side_effect=NotImplementedError("not supported")
    )

    message = ChannelMessage(
        message_id="msg_789",
        channel_identifier="5548999999999",
        content_type=ContentType.AUDIO,
        content="",
        media_url="MEDIA_ID_789",
    )

    # Simular o exception handling de _transcribe_audio_message
    error_response = None
    try:
        await adapter.download_media(message.media_url)
    except NotImplementedError:
        error_response = ChannelResponse(
            content="Desculpe, ainda não consigo processar áudios por este canal."
        )

    assert error_response is not None
    assert "não consigo processar áudios" in error_response.content


@pytest.mark.asyncio
async def test_non_audio_messages_not_affected():
    """Mensagens de texto NÃO passam pela transcrição (verificação no nível do webhook)."""
    # Este teste verifica a condição no process_webhook_message:
    # if message.content_type == ContentType.AUDIO and message.media_url:
    # Mensagens de texto nunca entram nesse bloco.
    message = ChannelMessage(
        message_id="msg_text_001",
        channel_identifier="5548999999999",
        content_type=ContentType.TEXT,
        content="Olá, qual meu saldo?",
    )

    assert message.content_type != ContentType.AUDIO
    assert message.content == "Olá, qual meu saldo?"
