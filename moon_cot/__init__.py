"""
moon_cot — Generic Chain-of-Thought PDF → structured JSON extraction engine.

Package layout
--------------
moon_cot/
  core/
    schema_discovery.py  — LLM-inferred field schema
    iteration.py         — Generic 5-iter loop with guardrails
    chain.py             — MoonCoT orchestrator (main entry point)
  extractors/
    ocr.py               — PyMuPDF + Tesseract layer (wraps dataprep ocr_layer)
    regex.py             — Domain-agnostic regex patterns
  llm/
    base.py              — BaseLLMAdapter ABC
    ollama_adapter.py    — Ollama REST client
    gemini_adapter.py    — Google Gemini (wraps dataprep GeminiService)
  validators/
    schema_val.py        — JSON schema compliance checker
  quantum/
    oracle.py            — Classical validation → phase oracle
    grover.py            — PennyLane Grover circuit
    ibm_runner.py        — IBM Quantum backend switcher
  benchmark/
    metrics.py           — Extraction quality metrics
    runner.py            — Moon v1 vs v2 comparison
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Dict

import yaml

# ---------------------------------------------------------------------------
# Config loader (singleton)
# ---------------------------------------------------------------------------

_CONFIG: Dict[str, Any] = {}


def get_config() -> Dict[str, Any]:
    global _CONFIG
    if _CONFIG:
        return _CONFIG

    cfg_path = Path(__file__).parent.parent / "config.yaml"
    if cfg_path.exists():
        with open(cfg_path, "r", encoding="utf-8") as f:
            _CONFIG = yaml.safe_load(f) or {}
    return _CONFIG


# ---------------------------------------------------------------------------
# Logger
# ---------------------------------------------------------------------------

def _setup_logger() -> logging.Logger:
    cfg = get_config()
    level_name = os.environ.get("LOG_LEVEL", cfg.get("logging", {}).get("level", "INFO"))
    level = getattr(logging, level_name.upper(), logging.INFO)

    log = logging.getLogger("moon_cot")
    if not log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                              datefmt="%H:%M:%S")
        )
        log.addHandler(handler)
    log.setLevel(level)
    return log


logger = _setup_logger()
