"""Local speech transcription service powered by Faster-Whisper."""

from __future__ import annotations

import logging
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.services.ffmpeg_service import extract_audio_wav

logger = logging.getLogger(__name__)

_MODEL_CACHE: dict[tuple[str, str, str], Any] = {}

MODEL_ALIASES = {
    "Whisper tiny": "tiny",
    "Whisper base": "base",
    "Whisper small": "small",
    "Whisper large v3": "large-v3",
    "tiny": "tiny",
    "base": "base",
    "small": "small",
    "medium": "medium",
    "large-v3": "large-v3",
}

LANGUAGE_ALIASES = {
    "Auto-detect": None,
    "auto": None,
    "English": "en",
    "Spanish": "es",
    "French": "fr",
    "German": "de",
    "Hindi": "hi",
    "Japanese": "ja",
    "Portuguese": "pt",
}


@dataclass
class TranscriptSegmentResult:
    index: int
    start_time: float
    end_time: float
    text: str
    words: list[dict[str, Any]]
    confidence: float | None


@dataclass
class TranscriptionResult:
    detected_language: str
    duration: float
    model_name: str
    full_text: str
    segments: list[TranscriptSegmentResult]


def normalize_model_name(name: str | None) -> str:
    if not name:
        return get_settings().WHISPER_MODEL
    return MODEL_ALIASES.get(name.strip(), name.strip())


def normalize_language(lang: str | None) -> str | None:
    if not lang:
        return None
    return LANGUAGE_ALIASES.get(lang.strip(), lang.strip().lower()[:5] if len(lang.strip()) <= 5 else None)


def _load_whisper_model(model_name: str) -> Any:
    settings = get_settings()
    key = (model_name, settings.WHISPER_DEVICE, settings.WHISPER_COMPUTE_TYPE)
    if key not in _MODEL_CACHE:
        from faster_whisper import WhisperModel

        logger.info("Loading Faster-Whisper model=%s device=%s compute=%s", *key)
        _MODEL_CACHE[key] = WhisperModel(
            model_name,
            device=settings.WHISPER_DEVICE,
            compute_type=settings.WHISPER_COMPUTE_TYPE,
        )
    return _MODEL_CACHE[key]


def transcribe_video(
    video_path: Path,
    *,
    model_name: str | None = None,
    language: str | None = None,
) -> TranscriptionResult:
    """Extract mono 16kHz WAV and run Faster-Whisper locally."""
    resolved_model = normalize_model_name(model_name)
    resolved_lang = normalize_language(language)

    with tempfile.TemporaryDirectory(prefix="sf_whisper_") as tmpdir:
        wav_path = Path(tmpdir) / "audio.wav"
        has_audio = extract_audio_wav(video_path, wav_path, sample_rate=16000)
        if not has_audio:
            raise RuntimeError("No audio stream found in source video for transcription.")

        model = _load_whisper_model(resolved_model)
        segments_iter, info = model.transcribe(
            str(wav_path),
            language=resolved_lang,
            word_timestamps=True,
            vad_filter=True,
        )

        segments: list[TranscriptSegmentResult] = []
        full_parts: list[str] = []
        for idx, seg in enumerate(segments_iter):
            text = (seg.text or "").strip()
            if not text:
                continue
            words = [
                {
                    "word": (w.word or "").strip(),
                    "start": round(float(w.start), 3),
                    "end": round(float(w.end), 3),
                    "probability": round(float(w.probability), 3),
                }
                for w in (getattr(seg, "words", None) or [])
                if (w.word or "").strip()
            ]
            segments.append(
                TranscriptSegmentResult(
                    index=idx,
                    start_time=round(float(seg.start), 3),
                    end_time=round(float(seg.end), 3),
                    text=text,
                    words=words,
                    confidence=round(float(getattr(seg, "avg_logprob", 0.0)), 3)
                    if getattr(seg, "avg_logprob", None) is not None
                    else None,
                )
            )
            full_parts.append(text)

        return TranscriptionResult(
            detected_language=str(getattr(info, "language", None) or resolved_lang or "en"),
            duration=round(float(getattr(info, "duration", 0.0) or 0.0), 3),
            model_name=resolved_model,
            full_text=" ".join(full_parts),
            segments=segments,
        )
