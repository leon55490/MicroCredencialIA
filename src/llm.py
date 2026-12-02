"""Cliente HTTP desacoplado para comunicarse con Ollama localmente.

No asume que el servidor o el modelo estén disponibles: verifica su estado
y devuelve diagnósticos claros en caso de fallo.
"""

from __future__ import annotations

import time
from typing import Any

import requests

from src.config import (
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    OLLAMA_OPTIONS,
    OLLAMA_TIMEOUT_SECONDS,
)


def check_ollama_status(
    base_url: str = OLLAMA_BASE_URL,
    expected_model: str = OLLAMA_MODEL,
    timeout: int = 5,
) -> dict[str, Any]:
    """Comprueba si el servidor Ollama responde y si el modelo requerido está descargado."""
    try:
        resp = requests.get(f"{base_url}/api/tags", timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
        models = [m.get("name", "") for m in payload.get("models", [])]
        model_present = any(
            m == expected_model or m.startswith(f"{expected_model}:")
            for m in models
        )
        return {
            "available": True,
            "model_present": model_present,
            "expected_model": expected_model,
            "installed_models": models,
            "error": None if model_present else (
                f"Ollama está activo, pero no se encontró '{expected_model}'. "
                f"Ejecuta: ollama pull {expected_model}"
            ),
        }
    except requests.RequestException as exc:
        return {
            "available": False,
            "model_present": False,
            "expected_model": expected_model,
            "installed_models": [],
            "error": (
                "No se pudo conectar con Ollama en http://localhost:11434. "
                f"Verifica que Ollama esté abierto (`ollama serve`). Detalle: {exc}"
            ),
        }


def chat_ollama(
    messages: list[dict[str, str]],
    model: str = OLLAMA_MODEL,
    options: dict[str, Any] | None = None,
    base_url: str = OLLAMA_BASE_URL,
    timeout: int = OLLAMA_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Envía una conversación a /api/chat en Ollama y devuelve texto, tiempos y tokens."""
    merged_options = {**OLLAMA_OPTIONS, **(options or {})}
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": merged_options,
    }
    t0 = time.perf_counter()
    try:
        resp = requests.post(
            f"{base_url}/api/chat",
            json=payload,
            timeout=timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        elapsed = time.perf_counter() - t0
        content = data.get("message", {}).get("content", "").strip()
        return {
            "ok": True,
            "content": content,
            "model": data.get("model", model),
            "latency_s": round(elapsed, 3),
            "prompt_tokens": data.get("prompt_eval_count", 0),
            "completion_tokens": data.get("eval_count", 0),
            "error": None,
        }
    except requests.RequestException as exc:
        elapsed = time.perf_counter() - t0
        return {
            "ok": False,
            "content": "",
            "model": model,
            "latency_s": round(elapsed, 3),
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "error": f"Error al consultar Ollama ({model}): {exc}",
        }
