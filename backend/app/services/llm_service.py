"""Replaceable AI provider abstraction with Ollama as the local zero-budget default."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.security import validate_external_url

logger = logging.getLogger(__name__)


class AIProviderUnavailableError(RuntimeError):
    """Raised when the configured AI provider cannot be reached or returns an invalid response."""


@dataclass
class CandidateProposal:
    title: str
    hook: str
    description: str
    category: str
    start_time: float
    end_time: float
    highlight_score: float
    selection_reason: str
    transcript_text: str


@dataclass
class LLMCallResult:
    candidates: list[CandidateProposal]
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    duration_ms: int


def _normalize_ollama_root(base_url: str) -> str:
    clean = (base_url or get_settings().OLLAMA_BASE_URL).strip().rstrip("/")
    if clean.endswith("/v1"):
        clean = clean[:-3]
    return clean


async def check_ollama_status(base_url: str | None = None) -> dict[str, Any]:
    root = _normalize_ollama_root(base_url or get_settings().OLLAMA_BASE_URL)
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.get(f"{root}/api/tags")
            resp.raise_for_status()
            data = resp.json()
            models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
            return {
                "available": True,
                "provider": "Ollama",
                "base_url": root,
                "models": models,
                "message": f"Connected to Ollama ({len(models)} local model(s) installed).",
            }
    except Exception as exc:
        return {
            "available": False,
            "provider": "Ollama",
            "base_url": root,
            "models": [],
            "message": (
                f"Ollama is unavailable at {root} ({exc}). "
                "Install Ollama from https://ollama.com and run: ollama pull llama3.2"
            ),
        }


async def test_provider_connection(
    provider_name: str, model: str, base_url: str = "", api_key: str = ""
) -> dict[str, Any]:
    if provider_name == "Ollama":
        status_info = await check_ollama_status(base_url or get_settings().OLLAMA_BASE_URL)
        if status_info["available"] and model:
            installed = status_info["models"]
            has_model = any(m == model or m.startswith(f"{model}:") for m in installed)
            if not has_model and installed:
                status_info["message"] += f" Note: model '{model}' not yet pulled (run: ollama pull {model})."
        return status_info

    if not base_url:
        return {
            "available": False,
            "provider": provider_name,
            "models": [],
            "message": "Provide a valid HTTP/HTTPS base URL for custom OpenAI-compatible providers, or use local Ollama.",
        }

    try:
        safe_url = validate_external_url(base_url, resolve_dns=False)
    except ValueError as exc:
        return {"available": False, "provider": provider_name, "models": [], "message": str(exc)}

    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(f"{safe_url.rstrip('/')}/models", headers=headers)
            resp.raise_for_status()
            payload = resp.json()
            models = [item.get("id", "") for item in payload.get("data", []) if item.get("id")]
            return {
                "available": True,
                "provider": provider_name,
                "base_url": safe_url,
                "models": models[:25],
                "message": f"Connected to {provider_name} endpoint.",
            }
    except Exception as exc:
        return {
            "available": False,
            "provider": provider_name,
            "models": [],
            "message": f"Connection test failed for {provider_name}: {exc}",
        }


async def discover_clips_with_ollama(
    *,
    segments: list[dict[str, Any]],
    scenes: list[dict[str, Any]],
    video_duration: float,
    target_clip_duration: int = 30,
    ai_preference: str = "Balanced",
    model: str | None = None,
    base_url: str | None = None,
) -> LLMCallResult:
    """Use local Ollama to rank and extract high-impact short-form clip candidates from real transcript & scenes."""
    settings = get_settings()
    chosen_model = (model or settings.OLLAMA_MODEL).strip()
    root = _normalize_ollama_root(base_url or settings.OLLAMA_BASE_URL)

    if not segments:
        raise AIProviderUnavailableError(
            "Cannot discover dialogue clips without transcript segments. Ensure the video has audible speech."
        )

    transcript_lines = "\n".join(
        f"[{seg['start_time']:.2f} - {seg['end_time']:.2f}] {seg['text']}"
        for seg in segments[:180]
    )
    scene_lines = ", ".join(
        f"{s['start_time']:.2f}-{s['end_time']:.2f} (motion={s['motion_score']})"
        for s in scenes[:40]
    )

    system_prompt = (
        "You are an expert short-form video editor. Identify the strongest viral short-form clip candidates "
        "from the provided timestamped transcript and scene boundaries. "
        "Every start_time and end_time MUST come directly from real sentence boundaries in the transcript and stay "
        f"within [0, {video_duration:.2f}]. Never invent transcript quotes. "
        "Return strict JSON matching: "
        '{"clips":[{"title":"...","hook":"...","description":"...","category":"Story|Insight|Visual|Tutorial|Highlight",'
        '"start_time":0.0,"end_time":15.0,"highlight_score":88,"selection_reason":"..."}]}'
    )
    user_prompt = (
        f"Target clip duration: ~{target_clip_duration}s (minimum 5s, maximum {min(180.0, video_duration):.1f}s).\n"
        f"Style preference: {ai_preference}.\n"
        f"Video total duration: {video_duration:.2f}s.\n"
        f"Detected scenes: {scene_lines or 'None'}\n\n"
        f"Transcript:\n{transcript_lines}\n\n"
        "Select 2 to 5 non-overlapping high-value clips."
    )

    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                f"{root}/api/chat",
                json={
                    "model": chosen_model,
                    "format": "json",
                    "stream": False,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            if resp.status_code == 404:
                raise AIProviderUnavailableError(
                    f"Ollama model '{chosen_model}' is not installed. Run: ollama pull {chosen_model}"
                )
            resp.raise_for_status()
            payload = resp.json()
    except AIProviderUnavailableError:
        raise
    except Exception as exc:
        raise AIProviderUnavailableError(
            f"Local Ollama inference failed at {root}: {exc}. "
            f"Verify Ollama is running (`ollama serve`) and model `{chosen_model}` is pulled."
        ) from exc

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    raw_content = payload.get("message", {}).get("content", "")
    try:
        parsed = json.loads(raw_content)
    except json.JSONDecodeError as exc:
        raise AIProviderUnavailableError(f"Ollama returned non-JSON output: {raw_content[:200]}") from exc

    raw_clips = parsed.get("clips") if isinstance(parsed, dict) else None
    if not isinstance(raw_clips, list) or not raw_clips:
        raise AIProviderUnavailableError("Ollama returned no clip candidates for this transcript.")

    candidates: list[CandidateProposal] = []
    for item in raw_clips:
        if not isinstance(item, dict):
            continue
        s = max(0.0, float(item.get("start_time", 0.0)))
        e = min(video_duration, float(item.get("end_time", 0.0)))
        if e - s < 2.0:
            continue
        # Extract exact real transcript text spanning [s, e]
        matched_text = " ".join(
            seg["text"]
            for seg in segments
            if seg["end_time"] >= s and seg["start_time"] <= e
        ).strip()
        if not matched_text:
            matched_text = segments[0]["text"]
        candidates.append(
            CandidateProposal(
                title=str(item.get("title") or "Highlight clip")[:180],
                hook=str(item.get("hook") or "")[:320],
                description=str(item.get("description") or "")[:500],
                category=str(item.get("category") or "Insight")[:50],
                start_time=round(s, 3),
                end_time=round(e, 3),
                highlight_score=round(max(1.0, min(100.0, float(item.get("highlight_score", 80)))), 1),
                selection_reason=str(item.get("selection_reason") or "Selected by AI transcript & scene scoring.")[:500],
                transcript_text=matched_text,
            )
        )

    if not candidates:
        raise AIProviderUnavailableError("Ollama clip timestamps fell outside valid video boundaries.")

    candidates.sort(key=lambda c: c.highlight_score, reverse=True)
    return LLMCallResult(
        candidates=candidates,
        provider="Ollama",
        model=chosen_model,
        prompt_tokens=int(payload.get("prompt_eval_count") or 0),
        completion_tokens=int(payload.get("eval_count") or 0),
        duration_ms=elapsed_ms,
    )
