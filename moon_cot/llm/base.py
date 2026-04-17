"""
moon_cot/llm/base.py — Abstract base class for all LLM adapters.

Every adapter must implement:
  generate(prompt)              → str   (text-only prompt)
  generate_multimodal(prompt, pdf_path) → str  (vision / multimodal)

Both methods return the raw model response text.  The caller is responsible
for parsing JSON out of the response.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class BaseLLMAdapter(ABC):
    """Pluggable LLM backend for the Moon CoT pipeline."""

    # Subclasses should set these for introspection / logging
    backend_name: str = "unknown"
    model_name: str = "unknown"

    @abstractmethod
    def generate(self, prompt: str) -> str:
        """Send a text-only prompt and return model output."""

    def generate_multimodal(self, prompt: str, pdf_path: Path) -> str:
        """
        Send a prompt together with a PDF file.

        Backends that do NOT support multimodal (e.g. Ollama text models)
        should override this to raise NotImplementedError so callers can
        fall back to the text-only path after OCR.
        """
        raise NotImplementedError(
            f"{self.__class__.__name__} does not support multimodal input. "
            "Use generate() after extracting text via OCR."
        )

    @property
    def supports_multimodal(self) -> bool:
        """Whether this adapter implements generate_multimodal."""
        return type(self).generate_multimodal is not BaseLLMAdapter.generate_multimodal
