"""
moon_cot/extractors/ocr.py — OCR layer wrapping the existing dataprep
processar_documento() function.

If the dataprep module is available the original implementation is reused
verbatim (zero duplication).  If not, a self-contained fallback using
PyMuPDF + Tesseract is provided.

Public API
----------
extract_text(pdf_path, doc_id, threshold) -> OcrExtractionResult
"""
from __future__ import annotations

import io
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from moon_cot import get_config, logger

# ---------------------------------------------------------------------------
# Try to import from dataprep (preferred — reuses battle-tested code)
# ---------------------------------------------------------------------------

_DATAPREP_DEFAULT = (
    Path(__file__).parent.parent.parent.parent / "Moon" / "dataprep"
)
_dataprep_path_str = os.environ.get("MOON_DATAPREP_PATH", str(_DATAPREP_DEFAULT))
_DATAPREP_PATH = Path(_dataprep_path_str)

_dataprep_available = False
if _DATAPREP_PATH.exists() and str(_DATAPREP_PATH) not in sys.path:
    sys.path.insert(0, str(_DATAPREP_PATH))

try:
    from ocr_layer import processar_documento as _processar_documento, OcrResult  # type: ignore[import]
    _dataprep_available = True
    logger.debug("[OCR] Using dataprep ocr_layer.processar_documento")
except ImportError:
    logger.debug("[OCR] dataprep not available — using built-in OCR fallback")


# ---------------------------------------------------------------------------
# Result dataclass (Moon v2 uses this regardless of which backend runs)
# ---------------------------------------------------------------------------

@dataclass
class PageMeta:
    page_num: int
    source: str       # "text" | "ocr" | "dropped"
    n_chars_raw: int
    n_chars_final: int
    approved: bool


@dataclass
class OcrExtractionResult:
    doc_id: int
    pdf_path: str
    pages: List[PageMeta] = field(default_factory=list)
    text: str = ""

    @property
    def stats(self) -> dict:
        total = len(self.pages)
        return {
            "total_pages":    total,
            "approved_pages": sum(1 for p in self.pages if p.approved),
            "ocr_pages":      sum(1 for p in self.pages if p.source == "ocr"),
            "dropped_pages":  sum(1 for p in self.pages if p.source == "dropped"),
            "total_chars":    sum(p.n_chars_final for p in self.pages if p.approved),
        }


# ---------------------------------------------------------------------------
# Adapter: dataprep OcrResult → OcrExtractionResult
# ---------------------------------------------------------------------------

def _adapt_dataprep_result(result: "OcrResult") -> OcrExtractionResult:
    pages = [
        PageMeta(
            page_num=p.page_num,
            source=p.source,
            n_chars_raw=p.n_chars_raw,
            n_chars_final=p.n_chars_final,
            approved=p.aprovada,
        )
        for p in result.pages
    ]
    return OcrExtractionResult(
        doc_id=result.doc_id,
        pdf_path=result.pdf_path,
        pages=pages,
        text=result.texto_final,
    )


# ---------------------------------------------------------------------------
# Fallback implementation (no dataprep dependency)
# ---------------------------------------------------------------------------

def _ocr_page_fallback(page, lang: str = "por") -> str:
    try:
        import pytesseract
        from PIL import Image

        mat = page.get_pixmap(dpi=200)
        img = Image.open(io.BytesIO(mat.tobytes("png")))
        return pytesseract.image_to_string(img, lang=lang)
    except ImportError:
        logger.warning("[OCR] pytesseract/Pillow not installed — OCR skipped.")
        return ""
    except Exception as exc:
        logger.debug(f"[OCR] Page OCR error: {exc}")
        return ""


def _extract_fallback(
    pdf_path: Path,
    doc_id: int,
    threshold: int,
) -> OcrExtractionResult:
    try:
        import fitz  # PyMuPDF
    except ImportError:
        raise ImportError(
            "PyMuPDF (fitz) is required: pip install pymupdf"
        )

    cfg = get_config().get("pipeline", {})
    lang = os.environ.get("OCR_LANG", cfg.get("ocr_language", "por"))

    doc = fitz.open(str(pdf_path))
    pages: List[PageMeta] = []
    texts: List[str] = []

    for page in doc:
        native_text = page.get_text()
        n_raw = len(native_text.replace(" ", "").replace("\n", ""))

        if n_raw >= threshold:
            source = "text"
            final_text = native_text
        else:
            ocr_text = _ocr_page_fallback(page, lang=lang)
            combined = native_text + "\n" + ocr_text
            n_final = len(combined.replace(" ", "").replace("\n", ""))
            if n_final >= threshold:
                source = "ocr"
                final_text = combined
            else:
                source = "dropped"
                final_text = ""

        n_final = len(final_text.replace(" ", "").replace("\n", ""))
        approved = source != "dropped"

        pages.append(PageMeta(
            page_num=page.number,
            source=source,
            n_chars_raw=n_raw,
            n_chars_final=n_final,
            approved=approved,
        ))
        if approved:
            texts.append(final_text)

    doc.close()
    return OcrExtractionResult(
        doc_id=doc_id,
        pdf_path=str(pdf_path),
        pages=pages,
        text="\n\n---\n\n".join(texts),
    )


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def extract_text(
    pdf_path: Path | str,
    doc_id: int = 0,
    threshold: Optional[int] = None,
) -> OcrExtractionResult:
    """
    Extract text from a PDF file, using OCR as fallback per page.

    Parameters
    ----------
    pdf_path : Path | str
        Path to the PDF.
    doc_id : int
        Identifier for logging purposes.
    threshold : int | None
        Minimum character count per page before OCR is triggered.
        Defaults to config.yaml pipeline.ocr_threshold (150).

    Returns
    -------
    OcrExtractionResult
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    cfg = get_config().get("pipeline", {})
    resolved_threshold = (
        threshold
        if threshold is not None
        else int(os.environ.get("OCR_MIN_CHARS_PER_PAGE",
                                cfg.get("ocr_threshold", 150)))
    )

    if _dataprep_available:
        raw = _processar_documento(pdf_path, doc_id=doc_id, threshold=resolved_threshold)
        return _adapt_dataprep_result(raw)

    return _extract_fallback(pdf_path, doc_id, resolved_threshold)
