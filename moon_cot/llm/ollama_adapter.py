"""
moon_cot/llm/ollama_adapter.py — LLM adapter for Ollama (local inference).

Uses the Ollama REST API:
  POST /api/generate   — text generation
  POST /api/chat       — chat-style (used for structured JSON output)

Configuration via config.yaml:
  llm.ollama_base_url  (default: http://localhost:11434)
  llm.ollama_model     (default: llama3.2)
  llm.temperature      (default: 0.1)
  llm.timeout_s        (default: 120)

Environment overrides:
  OLLAMA_BASE_URL, OLLAMA_MODEL
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict

import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from moon_cot import get_config, logger
from moon_cot.llm.base import BaseLLMAdapter


class OllamaAdapter(BaseLLMAdapter):
    """Adapter for locally-running Ollama inference server."""

    backend_name = "ollama"

    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
        temperature: float | None = None,
        timeout_s: int | None = None,
    ) -> None:
        cfg = get_config().get("llm", {})

        self.model_name = (
            model
            or os.environ.get("OLLAMA_MODEL")
            or cfg.get("ollama_model", "llama3.2")
        )
        self._base_url = (
            base_url
            or os.environ.get("OLLAMA_BASE_URL")
            or cfg.get("ollama_base_url", "http://localhost:11434")
        ).rstrip("/")
        self._temperature = temperature if temperature is not None else cfg.get("temperature", 0.1)
        self._timeout = timeout_s if timeout_s is not None else cfg.get("timeout_s", 120)

        logger.debug(
            f"[OllamaAdapter] model={self.model_name} base_url={self._base_url}"
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _post(self, endpoint: str, payload: Dict[str, Any]) -> str:
        url = f"{self._base_url}{endpoint}"
        resp = requests.post(url, json=payload, timeout=self._timeout)
        resp.raise_for_status()
        data = resp.json()
        # /api/generate returns {"response": "..."}
        # /api/chat    returns {"message": {"content": "..."}}
        if "response" in data:
            return data["response"]
        if "message" in data:
            return data["message"].get("content", "")
        return str(data)

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=15),
    )
    def generate(self, prompt: str) -> str:
        """Send a text prompt to Ollama and return the model's response."""
        payload: Dict[str, Any] = {
            "model": self.model_name,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": self._temperature,
                "num_predict": 4096,
            },
        }
        logger.debug(f"[OllamaAdapter] POST /api/generate (model={self.model_name})")
        result = self._post("/api/generate", payload)
        logger.debug(f"[OllamaAdapter] response length={len(result)}")
        return result

    # Ollama text models do not support native PDF vision;
    # generate_multimodal intentionally raises NotImplementedError
    # so the pipeline falls back to OCR → text path.
