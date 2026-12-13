"""TTS plugin: Kokoro text-to-speech synthesis."""

from __future__ import annotations

from typing import Any

from zeus.config import get_settings
from zeus.plugins.base import Tool, ZeusPlugin
from zeus.tts.kokoro_tts import KokoroTTS


class TTSPlugin(ZeusPlugin):
    name = "tts"
    version = "0.1.0"
    description = "Text-to-speech via Kokoro"
    capabilities: list[str] = []

    def get_tools(self) -> list[Tool]:
        return [
            Tool(
                name="tts.speak",
                description="Synthesize speech audio from text using Kokoro TTS.",
                parameters={
                    "type": "object",
                    "properties": {
                        "text": {"type": "string", "description": "Text to speak"},
                        "voice": {"type": "string", "description": "Voice id", "default": "af_bella"},
                        "speed": {"type": "number", "description": "Speech speed", "default": 1.0},
                        "lang": {"type": "string", "description": "Language code", "default": "en-us"},
                    },
                    "required": ["text"],
                    "additionalProperties": False,
                },
                handler=self._speak,
            )
        ]

    async def _speak(self, text: str, voice: str = "af_bella", speed: float = 1.0, lang: str = "en-us") -> dict[str, Any]:
        settings = get_settings()
        tts = KokoroTTS(
            model_path=settings.voice.kokoro_model_path,
            voices_path=settings.voice.kokoro_voices_path,
        )
        if not tts.is_available():
            return {"error": "kokoro-onnx not installed"}
        try:
            audio = tts.synthesize(text, voice=voice, speed=speed, lang=lang)
            return {"status": "ok", "bytes": len(audio)}
        except Exception as exc:
            return {"error": str(exc)}
