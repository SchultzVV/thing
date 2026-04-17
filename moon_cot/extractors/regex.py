"""
moon_cot/extractors/regex.py — Domain-agnostic regex extraction.

Contains common patterns reusable across document types, plus a generic
apply() function that tries every registered pattern against the document
text.

Usage
-----
from moon_cot.extractors.regex import apply_patterns, COMMON_PATTERNS

matches = apply_patterns(text)
# → {"cpf": "123.456.789-00", "cnpj": None, "date_br": "01/01/2024", ...}
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Common regex patterns (domain-agnostic)
# ---------------------------------------------------------------------------

COMMON_PATTERNS: Dict[str, str] = {
    # --- Brazilian documents ---
    "cpf":            r"\b(\d{3}\.\d{3}\.\d{3}-\d{2})\b",
    "cnpj":           r"\b(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})\b",
    "rg":             r"\b(\d{1,2}\.\d{3}\.\d{3}[-\s]?[0-9Xx])\b",
    "cep":            r"\b(\d{5}-\d{3})\b",

    # --- Dates ---
    "date_br":        r"\b(\d{2}/\d{2}/\d{4})\b",
    "date_iso":       r"\b(\d{4}-\d{2}-\d{2})\b",
    "date_long_pt":   (
        r"\b(\d{1,2}\s+de\s+"
        r"(?:janeiro|fevereiro|março|abril|maio|junho|julho|agosto|"
        r"setembro|outubro|novembro|dezembro)\s+de\s+\d{4})\b"
    ),

    # --- Numbers / measurements ---
    "area_ha":        r"(\d+[.,]\d*)\s*(?:ha|hectares?)\b",
    "area_m2":        r"(\d+[.,]\d*)\s*m[²2]\b",
    "vazao_m3":       r"(\d+(?:[.,]\d+)?)\s*m[³3]/(?:dia|s(?:eg(?:undo)?)?|ano)",
    "coord_utm_x":    r"[Xx]\s*=\s*(\d{6,8}[.,]\d{0,3})",
    "coord_utm_y":    r"[Yy]\s*=\s*(\d{6,8}[.,]\d{0,3})",
    "lat_lon":        r"(-?\d{1,2}[°º]\s*\d{1,2}['\u2019]\s*\d{1,2}(?:[.,]\d+)?[\"″]?)",

    # --- Financial ---
    "currency_brl":   r"R\$\s*(\d{1,3}(?:\.\d{3})*(?:,\d{2})?)",
    "currency_usd":   r"\$\s*(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)",

    # --- Contact ---
    "email":          r"\b([a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})\b",
    "phone_br":       r"(?:\+55\s?)?(?:\(?\d{2}\)?\s?)?(?:9\s?)?\d{4}[-\s]?\d{4}",
    "url":            r"https?://[^\s\"'<>]+",

    # --- Professional registrations (Brazil) ---
    "art_num":        (
        r"(?:N[oº°\.]+\s*ART(?:\s+ou\s+equivalente)?[^\d]{0,15}|ART\s+[Nn][oº°\.]+\s*)"
        r"([A-Z]{0,4}\d{5,13})"
    ),
    "ctf_num":        r"(?:CTF[/\-]?AIDA|CTF|AIDA)[^\d]{0,15}(\d{4,8})",
    "crea":           r"CREA[^\d]{0,10}(\d{4,8}(?:/[A-Z])?)",
    "cau":            r"CAU[^\d]{0,10}([A-Z]\d{5,8})",
    "car_num":        r"\b([A-Z]{2}-\d{7}-[A-Z0-9]{7,}(?:\.\d+)*)\b",
    "cod_atividade":  r"\b([A-Z]-\d{2}-\d{2}-\d)\b",
    "portaria":       r"[Pp]ortaria\s+(?:[Nn][oº°\.]+\s*)?(\d[\d./\-]+)",

    # --- Generic identifiers ---
    "process_num":    r"\b(\d{3}\.?\d{3}/\d{4})\b",
    "protocol_num":   r"(?:[Pp]rotocolo|[Nn][oº°\.]+)\s*[:\-]?\s*(\d[\d.\-/]{4,})",
}


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------

@dataclass
class RegexMatch:
    field: str
    value: str
    pattern: str
    span: Tuple[int, int]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _norm(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return nfkd.encode("ascii", "ignore").decode("ascii").lower()


def _first_match(pattern: str, text: str) -> Optional[str]:
    try:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            val = m.group(1) if m.lastindex and m.lastindex >= 1 else m.group(0)
            return val.strip() if val else None
    except re.error:
        pass
    return None


def _all_matches(pattern: str, text: str) -> List[str]:
    try:
        found = []
        for m in re.finditer(pattern, text, re.IGNORECASE):
            val = m.group(1) if m.lastindex and m.lastindex >= 1 else m.group(0)
            if val:
                found.append(val.strip())
        return found
    except re.error:
        return []


# ---------------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------------

def apply_patterns(
    text: str,
    patterns: Optional[Dict[str, str]] = None,
) -> Dict[str, Optional[str]]:
    """
    Apply every registered pattern to `text` and return the first match per key.

    Parameters
    ----------
    text : str
        Document text (post-OCR).
    patterns : dict | None
        Custom pattern dict; defaults to COMMON_PATTERNS.

    Returns
    -------
    dict mapping field_name → first matched value (or None).
    """
    resolved = patterns if patterns is not None else COMMON_PATTERNS
    return {key: _first_match(pat, text) for key, pat in resolved.items()}


def apply_pattern(pattern: str, text: str) -> Optional[str]:
    """Apply a single regex pattern and return the first capture group."""
    return _first_match(pattern, text)


def apply_pattern_all(pattern: str, text: str) -> List[str]:
    """Apply a single regex pattern and return ALL capture groups."""
    return _all_matches(pattern, text)


def extract_from_schema(
    text: str,
    schema: List,  # List[FieldDef] — FieldDef has optional regex_hint
) -> Dict[str, Optional[str]]:
    """
    Given a list of FieldDef objects, run regex extraction for every field
    that has a regex_hint defined.

    Parameters
    ----------
    text : str
    schema : list of FieldDef (from moon_cot.core.schema_discovery)

    Returns
    -------
    dict mapping field.name → matched value or None
    """
    results: Dict[str, Optional[str]] = {}
    for field_def in schema:
        if getattr(field_def, "regex_hint", None):
            results[field_def.name] = _first_match(field_def.regex_hint, text)
        else:
            results[field_def.name] = None
    return results
