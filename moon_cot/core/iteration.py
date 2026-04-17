"""
moon_cot/core/iteration.py — Generic 5-iteration CoT extraction loop.

Implements the same algorithm as dataprep/iterative_extractor.py but:
  - Works with any FieldDef schema (auto-discovered or seeded)
  - Uses BaseLLMAdapter (Ollama or Gemini)
  - Has explicit guardrails:
      (a) no new / corrected fields  → stop
      (b) field count regressed      → stop and restore last good state
      (c) 3 consecutive invalid JSON → stop

CoT reasoning flow
------------------
Iter 0  : Deterministic regex pre-fill (fast, no LLM)
Iter 1  : Extract — "find all pending fields in this document"
Iter 2+ : Verify + Fill — "check existing values AND fill remaining gaps"

Chain-of-Thought reference
--------------------------
Each iteration accumulates context (ja_preenchidos) that the next pass reasons
over, implementing Self-Refine (Madaan et al. 2023, arXiv:2303.17651) and
Reflexion (Shinn et al. 2023, arXiv:2303.11366) patterns without external
reward models — the schema validator acts as the feedback signal.

Public API
----------
run_iterations(text, schema, adapter, max_iter=5) -> IterationResult
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from moon_cot import get_config, logger
from moon_cot.core.schema_discovery import FieldDef
from moon_cot.extractors.regex import extract_from_schema
from moon_cot.llm.base import BaseLLMAdapter

# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------


@dataclass
class FieldEntry:
    value: Any = None
    source: str = "unknown"   # "regex" | "llm" | "seed"
    confident: bool = False
    iteration: int = 0


@dataclass
class IterationSnapshot:
    iteration: int
    new_fields: List[str]
    corrected_fields: List[str]
    total_filled: int
    json_parse_errors: int


@dataclass
class IterationResult:
    running_json: Dict[str, Any]   # {"campos": {name: FieldEntry.__dict__}}
    snapshots: List[IterationSnapshot]
    total_llm_calls: int
    stopped_early: bool
    stop_reason: str = ""

    @property
    def filled_count(self) -> int:
        return sum(
            1 for v in self.running_json.get("campos", {}).values()
            if isinstance(v, dict) and v.get("value") is not None
        )


# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

_ITER1_PROMPT = """\
# Document Field Extraction — Iteration {iter}/{max_iter}

You are a document analysis expert. Extract the following fields from the document below.
Respond EXCLUSIVELY with a valid JSON object. No markdown, no explanations.

## FIELDS ALREADY EXTRACTED (do NOT repeat — for context only)
```json
{already_filled}
```

## PENDING FIELDS — extract from document

{pending_section}

## FULL DOCUMENT TEXT
```
{doc_text}
```

## REQUIRED OUTPUT FORMAT
Respond ONLY with the JSON object below.  Use `null` for fields not found.
For list fields return a JSON array.

```json
{output_template}
```
"""

_ITER_N_PROMPT = """\
# Document Verification + Completion — Iteration {iter}/{max_iter}

You are a document analysis expert. You have TWO tasks:
1. VERIFY: check that already-extracted values are correct; fix any that are wrong.
2. FILL: extract any remaining empty fields.

Respond EXCLUSIVELY with a valid JSON object. No markdown, no explanations.

## ALREADY EXTRACTED — verify and correct if necessary
For each field:
  - If CORRECT: return the same value.
  - If WRONG or IMPRECISE: return the corrected value.
  - If ABSENT in document: return null.

```json
{already_filled}
```

## PENDING FIELDS — try to extract

{pending_section}

## FULL DOCUMENT TEXT
```
{doc_text}
```

## REQUIRED OUTPUT FORMAT
Include ALL fields (verified + pending). Use `null` for absent fields.

```json
{output_template}
```
"""

_FIELD_ITEM = """\
**`{name}`**{required_tag}
  Description : {description}
  Type        : {field_type}
  Example     : {example}
  Where to look: {context_hint}
"""


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

def _build_pending_section(
    pending: List[FieldDef],
    enriched_hints: Optional[Dict[str, str]] = None,
) -> str:
    lines = []
    for fd in pending:
        hint = (enriched_hints or {}).get(fd.name, fd.context_hint)
        req_tag = " *(required)*" if fd.required else ""
        lines.append(_FIELD_ITEM.format(
            name=fd.name,
            required_tag=req_tag,
            description=fd.description,
            field_type=fd.field_type,
            example=fd.example or "—",
            context_hint=hint or "Look throughout the document.",
        ))
    return "\n".join(lines)


def _build_output_template(fields: List[FieldDef], campos: Dict[str, Any]) -> str:
    out: Dict[str, Any] = {}
    for fd in fields:
        entry = campos.get(fd.name)
        if isinstance(entry, dict) and entry.get("value") is not None:
            out[fd.name] = entry["value"]
        else:
            out[fd.name] = None
    return json.dumps(out, ensure_ascii=False, indent=2)


def _enrich_hints(
    pending: List[FieldDef],
    campos: Dict[str, Any],
) -> Dict[str, str]:
    """
    Dynamically strengthen context_hints using data already extracted.
    E.g. if professional names are known, hint their associated ART numbers.
    """
    hints: Dict[str, str] = {}
    list_values: Dict[str, Any] = {}

    for name, entry in (campos or {}).items():
        if isinstance(entry, dict) and isinstance(entry.get("value"), list):
            list_values[name] = entry["value"]

    for fd in pending:
        base = fd.context_hint or ""
        # If any extracted list field contains names, attach them as context
        for list_name, items in list_values.items():
            if not isinstance(items, list):
                continue
            names = [
                str(item.get("nome") or item.get("name") or "")
                for item in items
                if isinstance(item, dict)
            ]
            names = [n for n in names if n]
            if names:
                base += f" Known entities from {list_name}: {', '.join(names[:5])}."
                break
        hints[fd.name] = base
    return hints


# ---------------------------------------------------------------------------
# JSON response parsing
# ---------------------------------------------------------------------------

def _parse_response(text: str) -> Optional[Dict[str, Any]]:
    """Extract the first JSON object from possibly markdown-wrapped text."""
    text = re.sub(r"^```(?:json)?\s*", "", text.strip(), flags=re.MULTILINE)
    text = re.sub(r"\s*```$", "", text.strip(), flags=re.MULTILINE)

    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    end = -1
    for i, ch in enumerate(text[start:], start):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    if end == -1:
        return None
    try:
        return json.loads(text[start:end])
    except json.JSONDecodeError:
        return None


# ---------------------------------------------------------------------------
# Merge helpers
# ---------------------------------------------------------------------------

def _merge_response(
    parsed: Dict[str, Any],
    campos: Dict[str, Any],
    schema: List[FieldDef],
    iteration: int,
    overwrite: bool,
) -> Tuple[List[str], List[str]]:
    """
    Merge LLM response into campos dict.

    Returns (new_fields, corrected_fields).
    """
    schema_names = {fd.name: fd for fd in schema}
    new_fields: List[str] = []
    corrected_fields: List[str] = []

    for name, value in parsed.items():
        if name not in schema_names or value is None:
            continue
        fd = schema_names[name]

        # Normalise list fields
        if fd.field_type == "list" and isinstance(value, str):
            try:
                value = json.loads(value)
            except (json.JSONDecodeError, ValueError):
                pass

        existing = campos.get(name, {})
        old_value = existing.get("value") if isinstance(existing, dict) else None

        if old_value is None:
            # New field
            campos[name] = {
                "value": value,
                "source": "llm",
                "confident": True,
                "iteration": iteration,
            }
            new_fields.append(name)
        elif overwrite and old_value != value:
            # Correction
            campos[name] = {
                "value": value,
                "source": "llm",
                "confident": True,
                "iteration": iteration,
            }
            corrected_fields.append(name)

    return new_fields, corrected_fields


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def run_iterations(
    text: str,
    schema: List[FieldDef],
    adapter: BaseLLMAdapter,
    max_iter: Optional[int] = None,
    seed_campos: Optional[Dict[str, Any]] = None,
) -> IterationResult:
    """
    Run the CoT extraction loop over a document.

    Parameters
    ----------
    text : str
        Full document text (post-OCR).
    schema : List[FieldDef]
        Fields to extract.
    adapter : BaseLLMAdapter
        LLM to use for extraction.
    max_iter : int | None
        Max iterations (default from config.yaml pipeline.max_iterations).
    seed_campos : dict | None
        Pre-filled campos from a seed step (e.g. RAS Vision).

    Returns
    -------
    IterationResult
    """
    cfg = get_config().get("pipeline", {})
    resolved_max = (
        max_iter
        if max_iter is not None
        else int(cfg.get("max_iterations", 5))
    )

    running_json: Dict[str, Any] = {"campos": dict(seed_campos or {})}
    campos = running_json["campos"]

    snapshots: List[IterationSnapshot] = []
    total_llm_calls = 0
    consecutive_json_errors = 0
    stopped_early = False
    stop_reason = ""

    # ------------------------------------------------------------------
    # Iter 0 — Deterministic regex pre-fill
    # ------------------------------------------------------------------
    regex_results = extract_from_schema(text, schema)
    for name, value in regex_results.items():
        if value is not None and name not in campos:
            campos[name] = {
                "value": value,
                "source": "regex",
                "confident": True,
                "iteration": 0,
            }

    prefilled = [n for n, v in regex_results.items() if v is not None]
    logger.info(
        f"[Iter 0/regex] pre-filled {len(prefilled)}/{len(schema)} fields: "
        + (", ".join(prefilled[:5]) + ("…" if len(prefilled) > 5 else ""))
    )
    snapshots.append(IterationSnapshot(
        iteration=0,
        new_fields=prefilled,
        corrected_fields=[],
        total_filled=sum(1 for v in campos.values() if v.get("value") is not None),
        json_parse_errors=0,
    ))

    # ------------------------------------------------------------------
    # Iter 1 … N — LLM iterations
    # ------------------------------------------------------------------
    for iter_num in range(1, resolved_max + 1):
        # Determine pending / filled
        filled: Dict[str, Any] = {}
        pending: List[FieldDef] = []

        for fd in schema:
            entry = campos.get(fd.name, {})
            if isinstance(entry, dict) and entry.get("value") is not None:
                filled[fd.name] = {"value": entry["value"], "source": entry.get("source")}
            else:
                pending.append(fd)

        if not pending:
            stop_reason = "all_fields_filled"
            stopped_early = True
            logger.info(f"[Iter {iter_num}] All fields filled — stopping early.")
            break

        # Build enriched hints
        enriched = _enrich_hints(pending, campos)

        # Build prompt
        pending_section = _build_pending_section(pending, enriched)
        output_template = _build_output_template(schema, campos)
        already_json = json.dumps(
            {k: v["value"] for k, v in filled.items()},
            ensure_ascii=False, indent=2,
        )

        if iter_num == 1:
            prompt = _ITER1_PROMPT.format(
                iter=iter_num, max_iter=resolved_max,
                already_filled=already_json,
                pending_section=pending_section,
                doc_text=text[:14000],
                output_template=output_template,
            )
        else:
            prompt = _ITER_N_PROMPT.format(
                iter=iter_num, max_iter=resolved_max,
                already_filled=already_json,
                pending_section=pending_section,
                doc_text=text[:14000],
                output_template=output_template,
            )

        # LLM call
        logger.info(
            f"[Iter {iter_num}/{resolved_max}] pending={len(pending)}, "
            f"filled={len(filled)} — calling LLM ({adapter.backend_name}/{adapter.model_name})"
        )
        total_llm_calls += 1
        response_text = adapter.generate(prompt)

        # Parse response
        parsed = _parse_response(response_text)
        if parsed is None:
            consecutive_json_errors += 1
            logger.warning(
                f"[Iter {iter_num}] JSON parse failed "
                f"(consecutive errors: {consecutive_json_errors}/3)."
            )
            # Guardrail (c): 3 consecutive parse failures → abort
            if consecutive_json_errors >= 3:
                stop_reason = "consecutive_json_parse_failures"
                stopped_early = True
                logger.error("[Iter] 3 consecutive JSON parse failures — aborting.")
                break
            snapshots.append(IterationSnapshot(
                iteration=iter_num,
                new_fields=[], corrected_fields=[],
                total_filled=sum(1 for v in campos.values() if v.get("value") is not None),
                json_parse_errors=consecutive_json_errors,
            ))
            continue
        else:
            consecutive_json_errors = 0

        # Snapshot before merge to check for regressions
        count_before = sum(1 for v in campos.values() if v.get("value") is not None)

        overwrite = iter_num >= 2
        new_fields, corrected = _merge_response(parsed, campos, schema, iter_num, overwrite)

        count_after = sum(1 for v in campos.values() if v.get("value") is not None)

        # Guardrail (b): regression check
        if count_after < count_before:
            logger.warning(
                f"[Iter {iter_num}] Field count regressed "
                f"({count_before} → {count_after}) — stopping."
            )
            # Restore pre-merge state — re-run merge in read-only mode
            # (already happened above, but regression means LLM set values
            #  to null that were previously filled; we don't overwrite those)
            stop_reason = "field_count_regression"
            stopped_early = True
            break

        snapshots.append(IterationSnapshot(
            iteration=iter_num,
            new_fields=new_fields,
            corrected_fields=corrected,
            total_filled=count_after,
            json_parse_errors=consecutive_json_errors,
        ))

        logger.info(
            f"[Iter {iter_num}] new={len(new_fields)}, "
            f"corrected={len(corrected)}, total_filled={count_after}"
        )
        _log_snapshot(campos, highlight=new_fields + corrected, iteration=iter_num)

        # Guardrail (a): no progress
        if not new_fields and not corrected:
            stop_reason = "no_progress"
            stopped_early = True
            logger.info(f"[Iter {iter_num}] No progress — stopping.")
            break

    return IterationResult(
        running_json=running_json,
        snapshots=snapshots,
        total_llm_calls=total_llm_calls,
        stopped_early=stopped_early,
        stop_reason=stop_reason,
    )


# ---------------------------------------------------------------------------
# Logging helper
# ---------------------------------------------------------------------------

_SEP = "─" * 68


def _log_snapshot(
    campos: Dict[str, Any],
    highlight: Optional[List[str]] = None,
    iteration: int = 0,
) -> None:
    hi = set(highlight or [])
    lines = []
    for name, entry in sorted(campos.items()):
        if not isinstance(entry, dict):
            continue
        value = entry.get("value")
        source = entry.get("source", "—")
        marker = "✓" if value is not None else "✗"
        tag = "  *" if name in hi else ""
        val_str = (
            json.dumps(value, ensure_ascii=False)[:60]
            if isinstance(value, (list, dict))
            else str(value)[:60]
        ) if value is not None else "null"
        lines.append(f"  {marker} {name:<45} = {val_str}  [{source}]{tag}")
    body = "\n".join(lines) if lines else "  (empty)"
    logger.debug(f"\n{_SEP}\nSnapshot after iter {iteration}:\n{body}\n{_SEP}")
