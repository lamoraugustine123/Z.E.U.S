"""Kokoro TTS wrapper (open-source text-to-speech)."""

from __future__ import annotations

from pathlib import Path
from typing import Any


class KokoroTTS:
    """Kokoro TTS synthesis backend.

    Kokoro is an open-weight TTS model (ONNX). Requires the kokoro-onnx
    package and a model file + voices bundle.
    """

    def __init__(self, model_path: str | None = None, voices_path: str | None = None):
        self.model_path = Path(model_path) if model_path else None
        self.voices_path = Path(voices_path) if voices_path else None
        self._session: Any = None
        self._voices: dict[str, Any] = {}

    def is_available(self) -> bool:
        try:
            import kokoro_onnx  # type: ignore  # noqa: F401
            return True
        except ImportError:
            return False

    def load(self) -> None:
        if self._session is not None:
            return
        try:
            from kokoro_onnx import Kokoro  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "kokoro-onnx is not installed. Run: pip install kokoro-onnx"
            ) from exc

        if self.model_path is None or not self.model_path.exists():
            raise FileNotFoundError(f"Kokoro model not found: {self.model_path}")
        self._session = Kokoro(str(self.model_path), str(self.voices_path) if self.voices_path else None)

    def synthesize(self, text: str, voice: str = "af_bella", speed: float = 1.0, lang: str = "en-us") -> bytes:
        """Synthesize text to WAV audio bytes."""
        self.load()
        import numpy as np  # type: ignore

        samples, sample_rate = self._session.create(
            text, voice=voice, speed=speed, lang=lang
        )
        import io
        import wave

        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            pcm = (samples * 32767).astype(np.int16)
            wf.writeframes(pcm.tobytes())
        return buffer.getvalue()

    def list_voices(self) -> list[str]:
        self.load()
        return list(self._voices.keys()) if self._voices else ["af_bella", "af_sarah", "am_adam"]
