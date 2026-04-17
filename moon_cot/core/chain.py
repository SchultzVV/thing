"""
moon_cot/core/chain.py — MoonCoT orchestrator.

Orchestrates the full PDF → structured JSON extraction pipeline:

  1. OCR          — PyMuPDF + Tesseract (or direct Gemini vision)
  2. Schema       — Auto-discover or use provided seed
  3. Regex        — Deterministic pre-fill (iter 0)
  4. CoT loop     — up to N LLM iterations with self-refine guardrails
  5. Validation   — Schema compliance + optional custom rule set

Chain-of-Thought architecture follows:
  - Self-Refine (Madaan et al. 2023, arXiv:2303.17651)
  - Reflexion (Shinn et al. 2023, arXiv:2303.11366)
  - ReAct pattern (Yao et al. 2023, arXiv:2210.03629)

Usage
-----
from moon_cot.core.chain import MoonCoT
from moon_cot.llm.factory import build_adapter

adapter = build_adapter()                         # picks from config.yaml
cot = MoonCoT(adapter=adapter)
result = cot.process("path/to/form.pdf")
print(result.output_json)
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from moon_cot import get_config, logger
from moon_cot.core.iteration import IterationResult, run_iterations
from moon_cot.core.schema_discovery import FieldDef, discover_schema
from moon_cot.extractors.ocr import OcrExtractionResult, extract_text
from moon_cot.llm.base import BaseLLMAdapter
from moon_cot.validators.schema_val import ValidationReport, validate

# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------


@dataclass
class MoonResult:
    pdf_path: str
    schema: List[FieldDef]
    iteration_result: IterationResult
    validation_report: ValidationReport
    ocr_stats: dict

    @property
    def output_json(self) -> Dict[str, Any]:
        """Final extracted JSON — flat dict of field_name → value."""
        return {
            name: entry.get("value")
            for name, entry in self.iteration_result.running_json.get("campos", {}).items()
            if isinstance(entry, dict)
        }

    @property
    def output_json_with_meta(self) -> Dict[str, Any]:
        """Full running_json including source and iteration metadata."""
        return self.iteration_result.running_json

    def to_report(self) -> dict:
        return {
            "pdf": self.pdf_path,
            "schema_fields": len(self.schema),
            "filled_fields": self.iteration_result.filled_count,
            "llm_calls": self.iteration_result.total_llm_calls,
            "stopped_early": self.iteration_result.stopped_early,
            "stop_reason": self.iteration_result.stop_reason,
            "validation": self.validation_report.as_dict(),
            "ocr": self.ocr_stats,
            "output": self.output_json,
        }


# ---------------------------------------------------------------------------
# MoonCoT orchestrator
# ---------------------------------------------------------------------------


class MoonCoT:
    """
    Main entry point for the Moon chain-of-thought extraction pipeline.

    Parameters
    ----------
    adapter : BaseLLMAdapter
        LLM backend (Ollama or Gemini).
    seed_schema : list | None
        Optional pre-defined fields (hybrid / seed schema modes).
    max_iter : int | None
        Override max iterations from config.
    custom_rules : callable | None
        Optional function(running_json, schema) -> dict of extra validation
        rules.  Must return a dict compatible with ValidationReport.as_dict().
    """

    def __init__(
        self,
        adapter: BaseLLMAdapter,
        seed_schema: Optional[List[FieldDef]] = None,
        max_iter: Optional[int] = None,
        custom_rules=None,
    ) -> None:
        self.adapter = adapter
        self.seed_schema = seed_schema
        self.max_iter = max_iter
        self.custom_rules = custom_rules

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def process(
        self,
        pdf_path: str | Path,
        doc_id: int = 0,
        schema_mode: Optional[str] = None,
    ) -> MoonResult:
        """
        Full pipeline: PDF → OCR → schema → regex → CoT loop → validation.

        Parameters
        ----------
        pdf_path : str | Path
        doc_id : int
            Identifier for logging (e.g. database id).
        schema_mode : str | None
            Override config schema.mode ("auto" | "seed" | "hybrid").

        Returns
        -------
        MoonResult
        """
        pdf_path = Path(pdf_path)
        logger.info(f"[MoonCoT] Processing: {pdf_path.name}")

        # --- Step 1: OCR -----------------------------------------------
        logger.info("[MoonCoT] Step 1/5 — OCR")
        ocr_result: OcrExtractionResult = extract_text(pdf_path, doc_id=doc_id)
        logger.info(
            f"[MoonCoT] OCR complete: "
            f"{ocr_result.stats['approved_pages']}/{ocr_result.stats['total_pages']} pages, "
            f"{ocr_result.stats['total_chars']} chars"
        )
        text = ocr_result.text

        # --- Step 2: Schema discovery ----------------------------------
        logger.info("[MoonCoT] Step 2/5 — Schema discovery")
        schema = discover_schema(
            text=text,
            adapter=self.adapter,
            seed_schema=self.seed_schema,
            mode=schema_mode,
        )
        logger.info(f"[MoonCoT] Schema: {len(schema)} fields")

        # --- Step 3 + 4: Iteration loop (includes iter-0 regex) --------
        logger.info("[MoonCoT] Step 3-4/5 — Extraction iterations")
        iter_result = run_iterations(
            text=text,
            schema=schema,
            adapter=self.adapter,
            max_iter=self.max_iter,
        )
        logger.info(
            f"[MoonCoT] Extraction done: "
            f"{iter_result.filled_count}/{len(schema)} fields filled, "
            f"{iter_result.total_llm_calls} LLM calls"
        )

        # --- Step 5: Validation ----------------------------------------
        logger.info("[MoonCoT] Step 5/5 — Validation")
        val_report = validate(iter_result.running_json, schema)
        logger.info(
            f"[MoonCoT] Validation: score={val_report.score:.2%}, "
            f"passed={val_report.passed}"
        )

        return MoonResult(
            pdf_path=str(pdf_path),
            schema=schema,
            iteration_result=iter_result,
            validation_report=val_report,
            ocr_stats=ocr_result.stats,
        )

    def process_text(
        self,
        text: str,
        schema: Optional[List[FieldDef]] = None,
        schema_mode: Optional[str] = None,
    ) -> MoonResult:
        """
        Convenience method: run pipeline from already-extracted text (skip OCR).

        Useful for testing or when the caller handles OCR separately.
        """
        if schema is None:
            schema = discover_schema(
                text=text,
                adapter=self.adapter,
                seed_schema=self.seed_schema,
                mode=schema_mode,
            )

        iter_result = run_iterations(
            text=text,
            schema=schema,
            adapter=self.adapter,
            max_iter=self.max_iter,
        )
        val_report = validate(iter_result.running_json, schema)

        return MoonResult(
            pdf_path="<text_input>",
            schema=schema,
            iteration_result=iter_result,
            validation_report=val_report,
            ocr_stats={},
        )
