"""
Audio Transcription Service — Speech-to-Text via OpenAI Whisper

Transcreve áudios recebidos pelo WhatsApp em texto usando a API do
OpenAI Whisper. Segue o mesmo padrão de serviços isolados como
document_processor.py.

Formato do WhatsApp: OGG/OPUS (audio/ogg; codecs=opus)
Whisper aceita nativamente: mp3, mp4, mpeg, mpga, m4a, wav, webm, ogg
"""

import io
import logging
from dataclasses import dataclass
from typing import Optional

from openai import AsyncOpenAI

from app.core.config import settings

logger = logging.getLogger(__name__)

# Tamanho máximo de arquivo aceito pela Whisper API (25 MB)
WHISPER_MAX_FILE_SIZE = 25 * 1024 * 1024

# Mapeamento mime_type → extensão para nome do arquivo virtual
_MIME_TO_EXT = {
    "audio/ogg": "ogg",
    "audio/ogg; codecs=opus": "ogg",
    "audio/mpeg": "mp3",
    "audio/mp4": "m4a",
    "audio/wav": "wav",
    "audio/webm": "webm",
    "audio/x-wav": "wav",
    "audio/aac": "m4a",
}


@dataclass
class TranscriptionResult:
    """Resultado da transcrição de áudio."""

    text: str                          # Texto transcrito
    duration_seconds: Optional[float]  # Duração do áudio (se disponível)
    language: str                      # Idioma usado/detectado
    provider: str = "openai_whisper"   # Provider utilizado


class AudioTranscriptionError(Exception):
    """Erro durante a transcrição de áudio."""
    pass


class AudioTranscriber:
    """
    Transcreve áudio usando OpenAI Whisper API.

    Uso:
        transcriber = AudioTranscriber()
        result = await transcriber.transcribe(audio_bytes, "audio/ogg")
        print(result.text)  # "Qual o meu saldo?"
    """

    def __init__(self, api_key: Optional[str] = None):
        self._api_key = api_key or settings.OPENAI_API_KEY
        if not self._api_key:
            raise AudioTranscriptionError(
                "OPENAI_API_KEY not configured — required for audio transcription"
            )
        self._client = AsyncOpenAI(api_key=self._api_key)

    async def transcribe(
        self,
        audio_bytes: bytes,
        mime_type: str = "audio/ogg",
        language: str = "pt",
    ) -> TranscriptionResult:
        """
        Transcreve áudio em texto.

        Args:
            audio_bytes: Conteúdo binário do áudio.
            mime_type: MIME type do áudio (ex: "audio/ogg; codecs=opus").
            language: Código ISO 639-1 do idioma (default: "pt" para PT-BR).

        Returns:
            TranscriptionResult com o texto transcrito.

        Raises:
            AudioTranscriptionError: Se o áudio for inválido ou a API falhar.
        """
        # Validar tamanho
        if len(audio_bytes) > WHISPER_MAX_FILE_SIZE:
            raise AudioTranscriptionError(
                f"Áudio muito grande ({len(audio_bytes) / 1024 / 1024:.1f} MB). "
                f"Limite: {WHISPER_MAX_FILE_SIZE / 1024 / 1024:.0f} MB."
            )

        if len(audio_bytes) == 0:
            raise AudioTranscriptionError("Áudio vazio — nenhum conteúdo recebido.")

        # Determinar extensão pelo mime_type
        ext = _MIME_TO_EXT.get(mime_type, "ogg")
        filename = f"audio.{ext}"

        logger.info(
            f"[AudioTranscriber] Transcribing {len(audio_bytes) / 1024:.1f} KB "
            f"({mime_type}) with language={language}"
        )

        try:
            # Criar file-like object com nome (exigido pela API)
            audio_file = io.BytesIO(audio_bytes)
            audio_file.name = filename

            response = await self._client.audio.transcriptions.create(
                model="whisper-1",
                file=audio_file,
                language=language,
                response_format="verbose_json",
            )

            text = response.text.strip()
            duration = getattr(response, "duration", None)

            if not text:
                raise AudioTranscriptionError(
                    "Transcrição retornou vazia — áudio pode estar sem fala."
                )

            logger.info(
                f"[AudioTranscriber] Transcribed {duration or '?'}s → "
                f"{len(text)} chars: \"{text[:80]}...\""
            )

            return TranscriptionResult(
                text=text,
                duration_seconds=duration,
                language=language,
            )

        except AudioTranscriptionError:
            raise
        except Exception as e:
            logger.exception(f"[AudioTranscriber] Whisper API error: {e}")
            raise AudioTranscriptionError(
                f"Erro ao transcrever áudio: {e}"
            ) from e

    async def aclose(self) -> None:
        """Fecha o client HTTP."""
        await self._client.close()
