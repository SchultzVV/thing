"""
moon_cot/llm/gemini_adapter.py — LLM adapter wrapping the existing dataprep
GeminiService without duplicating its implementation.

Adds sys.path for /home/v/Desktop/Moon/dataprep so the original service
module can be imported directly.  Falls back gracefully if the dataprep
directory is not present (e.g. when running only Moon v2).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

from moon_cot import get_config, logger
from moon_cot.llm.base import BaseLLMAdapter

# ---------------------------------------------------------------------------
# Locate dataprep — allow override via MOON_DATAPREP_PATH env var
# ---------------------------------------------------------------------------

_DATAPREP_DEFAULT = Path(__file__).parent.parent.parent.parent / "Moon" / "dataprep"
_dataprep_path_str = os.environ.get("MOON_DATAPREP_PATH", str(_DATAPREP_DEFAULT))
_DATAPREP_PATH = Path(_dataprep_path_str)


def _ensure_dataprep_on_path() -> bool:
    if _DATAPREP_PATH.exists() and str(_DATAPREP_PATH) not in sys.path:
        sys.path.insert(0, str(_DATAPREP_PATH))
        return True
    return _DATAPREP_PATH.exists()


class GeminiAdapter(BaseLLMAdapter):
    """
    Thin wrapper around the existing dataprep GeminiService.

    Delegates all network / retry logic to the original implementation,
    so Moon v2 always stays in sync with production Gemini behaviour.
    """

    backend_name = "gemini"

    def __init__(self) -> None:
        if not _ensure_dataprep_on_path():
            raise ImportError(
                f"dataprep directory not found at {_DATAPREP_PATH}. "
                "Set MOON_DATAPREP_PATH env var to the correct path."
            )

        from services.gemini_service import GeminiService  # type: ignore[import]

        self._service = GeminiService()
        cfg = get_config().get("llm", {})
        self.model_name = os.environ.get(
            "MODEL_NAME", cfg.get("gemini_model", "gemini-2.5-flash")
        )
        logger.debug(f"[GeminiAdapter] model={self.model_name}")

    def generate(self, prompt: str) -> str:
        return self._service.generate_text(prompt)

    def generate_multimodal(self, prompt: str, pdf_path) -> str:
        """
        Send PDF bytes + prompt to Gemini multimodal API.

        Falls back to generate(prompt) if the PDF path is None.
        """
        if pdf_path is None:
            return self.generate(prompt)

        from pathlib import Path as _P
        pdf_path = _P(pdf_path)
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF not found: {pdf_path}")

        # Use the google.genai file API (inline bytes for PDFs ≤ 20 MB)
        from google import genai
        from google.genai import types

        api_key_fn = None
        try:
            from config import get_gemini_api_key  # type: ignore[import]
            api_key_fn = get_gemini_api_key
        except ImportError:
            pass

        api_key: Optional[str] = None
        if api_key_fn:
            api_key = api_key_fn()

        client = genai.Client(api_key=api_key) if api_key else genai.Client(vertexai=True)

        pdf_bytes = pdf_path.read_bytes()
        response = client.models.generate_content(
            model=self.model_name,
            contents=[
                types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"),
                prompt,
            ],
            config=types.GenerateContentConfig(temperature=0.1),
        )
        return response.text
