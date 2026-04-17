"""
moon_cot/core/schema_discovery.py — LLM-based JSON schema inference.

Given the raw text of a document, the LLM is asked to identify every
structured field it contains and return a machine-readable schema.
Optionally merges with a caller-supplied seed schema (hybrid mode).

Public API
----------
discover_schema(text, adapter, seed_schema=None, mode="hybrid") -> List[FieldDef]
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from moon_cot import get_config, logger
from moon_cot.llm.base import BaseLLMAdapter

# ---------------------------------------------------------------------------
# FieldDef — the universal field descriptor used throughout Moon v2
# ---------------------------------------------------------------------------

@dataclass
class FieldDef:
    """Describes a single extractable field in a document."""

    name: str                         # machine key  e.g. "contrato.numero"
    description: str = ""             # human label
    field_type: str = "str"           # "str" | "float" | "int" | "date" | "bool" | "list"
    regex_hint: Optional[str] = None  # Python re pattern for deterministic extraction
    example: str = ""                 # sample value for LLM prompts
    required: bool = False            # flag used by validation rules
    context_hint: str = ""            # where in the document to look


# ---------------------------------------------------------------------------
# Prompt template for schema discovery
# ---------------------------------------------------------------------------

_DISCOVER_PROMPT = """\
You are a document analysis expert. Below is the text of a document.
Identify ALL structured fields / data points present in it.

Return ONLY a JSON array.  Each element must have these keys:
  - "name":         machine-readable key using dot notation (e.g. "contrato.numero")
  - "description":  human-readable label in the document's language
  - "field_type":   one of: "str", "float", "int", "date", "bool", "list"
  - "example":      a sample value extracted from this very document
  - "regex_hint":   a Python re pattern that would reliably match this field, or null
  - "required":     true if the field is essential for document validity, else false
  - "context_hint": where in the document this field typically appears

Output format — a pure JSON array, no markdown, no text before or after:
[
  {{"name": "...", "description": "...", "field_type": "str", "example": "...", "regex_hint": null, "required": false, "context_hint": "..."}},
  ...
]

DOCUMENT TEXT:
{text}
"""

_EXTEND_PROMPT = """\
You are a document analysis expert. A document has already been partially analysed.

CURRENT SCHEMA (fields already identified):
{seed_json}

DOCUMENT TEXT:
{text}

Identify any fields that are MISSING from the current schema.
Return ONLY a JSON array of new fields (same format as above).
If no new fields are found, return an empty array [].

Output format — pure JSON array, no markdown:
[
  {{"name": "...", "description": "...", "field_type": "str", "example": "...", "regex_hint": null, "required": false, "context_hint": "..."}},
  ...
]
"""


# ---------------------------------------------------------------------------
# JSON parsing helpers
# ---------------------------------------------------------------------------

def _extract_json_array(text: str) -> List[Dict[str, Any]]:
    """Extract the first JSON array from arbitrary text (handles markdown fences)."""
    # Strip markdown code fences if present
    text = re.sub(r"^```(?:json)?\s*", "", text.strip(), flags=re.MULTILINE)
    text = re.sub(r"\s*```$", "", text.strip(), flags=re.MULTILINE)

    # Find the outermost [...] block
    start = text.find("[")
    if start == -1:
        return []
    depth = 0
    end = -1
    for i, ch in enumerate(text[start:], start):
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    if end == -1:
        return []

    try:
        return json.loads(text[start:end])
    except json.JSONDecodeError as exc:
        logger.warning(f"[SchemaDiscovery] JSON parse error: {exc}")
        return []


def _parse_field_defs(raw: List[Dict[str, Any]]) -> List[FieldDef]:
    """Convert raw LLM dicts to FieldDef objects, skipping malformed entries."""
    result: List[FieldDef] = []
    for item in raw:
        name = item.get("name", "").strip()
        if not name:
            continue
        result.append(FieldDef(
            name=name,
            description=str(item.get("description", "")),
            field_type=str(item.get("field_type", "str")),
            regex_hint=item.get("regex_hint") or None,
            example=str(item.get("example", "")),
            required=bool(item.get("required", False)),
            context_hint=str(item.get("context_hint", "")),
        ))
    return result


# ---------------------------------------------------------------------------
# Main discovery function
# ---------------------------------------------------------------------------

def discover_schema(
    text: str,
    adapter: BaseLLMAdapter,
    seed_schema: Optional[List[FieldDef]] = None,
    mode: Optional[str] = None,
) -> List[FieldDef]:
    """
    Infer the document schema from its text using an LLM.

    Parameters
    ----------
    text : str
        Document text (post-OCR).
    adapter : BaseLLMAdapter
        LLM adapter to use for inference.
    seed_schema : list | None
        Optional pre-defined field list (for hybrid/seed modes).
    mode : str | None
        "auto"   — LLM discovers fields from scratch (seed ignored).
        "seed"   — Use seed_schema as-is, no LLM call.
        "hybrid" — Merge LLM discoveries with seed_schema.
        Defaults to config.yaml schema.mode ("hybrid").

    Returns
    -------
    List[FieldDef]
    """
    cfg = get_config().get("schema", {})
    resolved_mode = mode or cfg.get("mode", "hybrid")

    # --- seed-only mode: skip LLM ---------------------------------------
    if resolved_mode == "seed":
        if not seed_schema:
            logger.warning("[SchemaDiscovery] mode=seed but no seed_schema provided.")
            return []
        return seed_schema

    # --- Pure auto discovery --------------------------------------------
    if resolved_mode == "auto" or not seed_schema:
        prompt = _DISCOVER_PROMPT.format(text=text[:12000])  # context budget
        logger.info("[SchemaDiscovery] Calling LLM for full schema discovery…")
        response = adapter.generate(prompt)
        raw = _extract_json_array(response)
        discovered = _parse_field_defs(raw)
        logger.info(f"[SchemaDiscovery] Discovered {len(discovered)} fields.")
        return discovered

    # --- Hybrid: extend seed with LLM -----------------------------------
    seed_names = {f.name for f in seed_schema}
    seed_json_str = json.dumps(
        [{"name": f.name, "description": f.description, "field_type": f.field_type}
         for f in seed_schema],
        ensure_ascii=False, indent=2,
    )
    prompt = _EXTEND_PROMPT.format(seed_json=seed_json_str, text=text[:12000])
    logger.info("[SchemaDiscovery] Calling LLM to extend seed schema…")
    response = adapter.generate(prompt)
    raw = _extract_json_array(response)
    new_fields = [f for f in _parse_field_defs(raw) if f.name not in seed_names]
    merged = seed_schema + new_fields
    logger.info(
        f"[SchemaDiscovery] Seed={len(seed_schema)} + LLM={len(new_fields)} "
        f"= {len(merged)} total fields."
    )
    return merged
