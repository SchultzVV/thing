"""
moon_cot/llm/factory.py — Build the correct adapter from config/env.
"""
from __future__ import annotations

import os

from moon_cot import get_config
from moon_cot.llm.base import BaseLLMAdapter


def build_adapter(backend: str | None = None) -> BaseLLMAdapter:
    """
    Instantiate and return the configured LLM adapter.

    Priority:
      1. `backend` argument (if provided)
      2. LLM_BACKEND env var
      3. config.yaml llm.backend
      4. Default: "ollama"
    """
    cfg = get_config().get("llm", {})
    resolved = (
        backend
        or os.environ.get("LLM_BACKEND")
        or cfg.get("backend", "ollama")
    ).lower()

    if resolved == "ollama":
        from moon_cot.llm.ollama_adapter import OllamaAdapter
        return OllamaAdapter()

    if resolved == "gemini":
        from moon_cot.llm.gemini_adapter import GeminiAdapter
        return GeminiAdapter()

    raise ValueError(
        f"Unknown LLM backend '{resolved}'. Supported: 'ollama', 'gemini'."
    )
