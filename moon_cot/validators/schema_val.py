"""
moon_cot/validators/schema_val.py — JSON schema compliance checker.

Validates that an extracted running_json satisfies the agreed FieldDef schema:
  1. All required fields are present and non-null.
  2. Field types match declared types.
  3. Fields with regex_hint conform to that pattern.

Returns a ValidationReport with per-field results and an overall pass/fail.

This is the classical "oracle function" used by the quantum layer:
  f(running_json) → 0 (invalid) | 1 (valid)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from moon_cot.core.schema_discovery import FieldDef

# ---------------------------------------------------------------------------
# Status codes
# ---------------------------------------------------------------------------

PASS    = "PASS"
FAIL    = "FAIL"
WARN    = "WARN"
SKIP    = "SKIP"

# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass
class FieldValidationResult:
    field_name: str
    status: str          # PASS | FAIL | WARN | SKIP
    detail: str = ""


@dataclass
class ValidationReport:
    field_results: List[FieldValidationResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(r.status != FAIL for r in self.field_results)

    @property
    def score(self) -> float:
        """Fraction of fields that PASS (ignoring SKIP)."""
        active = [r for r in self.field_results if r.status != SKIP]
        if not active:
            return 1.0
        return sum(1 for r in active if r.status == PASS) / len(active)

    @property
    def required_passed(self) -> bool:
        return all(
            r.status == PASS
            for r in self.field_results
            if r.field_name in self._required_names
        )

    # populated by validate()
    _required_names: List[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "passed": self.passed,
            "score": round(self.score, 4),
            "fields": {
                r.field_name: {"status": r.status, "detail": r.detail}
                for r in self.field_results
            },
        }

    def to_bit_vector(self, schema: List[FieldDef]) -> List[int]:
        """
        Return a per-field binary vector aligned to `schema` order.
        1 = PASS, 0 = FAIL or WARN or SKIP.
        Used as input to the quantum oracle.
        """
        lookup: Dict[str, str] = {r.field_name: r.status for r in self.field_results}
        return [1 if lookup.get(fd.name) == PASS else 0 for fd in schema]


# ---------------------------------------------------------------------------
# Type checkers
# ---------------------------------------------------------------------------

def _check_type(value, field_type: str) -> bool:
    if value is None:
        return False
    if field_type == "str":
        return isinstance(value, str) and len(value.strip()) > 0
    if field_type == "float":
        try:
            float(str(value).replace(",", "."))
            return True
        except ValueError:
            return False
    if field_type == "int":
        try:
            int(str(value).replace(".", "").replace(",", ""))
            return True
        except ValueError:
            return False
    if field_type == "date":
        for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
            try:
                datetime.strptime(str(value).strip(), fmt)
                return True
            except ValueError:
                pass
        return False
    if field_type == "bool":
        return isinstance(value, bool) or str(value).lower() in ("true", "false", "1", "0")
    if field_type == "list":
        return isinstance(value, list)
    return True  # unknown type — assume ok


# ---------------------------------------------------------------------------
# Main validation function
# ---------------------------------------------------------------------------

def validate(
    running_json: dict,
    schema: List[FieldDef],
) -> ValidationReport:
    """
    Validate extracted fields against the schema.

    Parameters
    ----------
    running_json : dict
        Current extraction state with structure:
        {"campos": {field_name: {"value": ..., "source": ..., ...}}}
    schema : List[FieldDef]

    Returns
    -------
    ValidationReport
    """
    campos = running_json.get("campos", {})
    results: List[FieldValidationResult] = []
    required_names: List[str] = []

    for fd in schema:
        entry = campos.get(fd.name, {})
        value = entry.get("value") if isinstance(entry, dict) else None

        # --- Required field missing ------------------------------------
        if fd.required:
            required_names.append(fd.name)
            if value is None:
                results.append(FieldValidationResult(
                    field_name=fd.name,
                    status=FAIL,
                    detail="Required field is null.",
                ))
                continue

        # --- Field absent (not required) --------------------------------
        if value is None:
            results.append(FieldValidationResult(
                field_name=fd.name,
                status=SKIP,
                detail="Field not extracted (not required).",
            ))
            continue

        # --- Type check -------------------------------------------------
        if not _check_type(value, fd.field_type):
            results.append(FieldValidationResult(
                field_name=fd.name,
                status=WARN,
                detail=f"Value '{str(value)[:40]}' does not match type '{fd.field_type}'.",
            ))
            continue

        # --- Regex format check -----------------------------------------
        if fd.regex_hint:
            try:
                if not re.search(fd.regex_hint, str(value), re.IGNORECASE):
                    results.append(FieldValidationResult(
                        field_name=fd.name,
                        status=WARN,
                        detail=f"Value '{str(value)[:40]}' does not match regex hint.",
                    ))
                    continue
            except re.error:
                pass  # invalid regex in schema — skip format check

        results.append(FieldValidationResult(
            field_name=fd.name,
            status=PASS,
            detail="OK",
        ))

    report = ValidationReport(field_results=results)
    report._required_names = required_names
    return report
