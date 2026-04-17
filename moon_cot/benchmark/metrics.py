"""
moon_cot/benchmark/metrics.py — Extraction quality metrics.

Compares Moon v2 output against a ground-truth JSON (e.g. Moon v1 output or
human-annotated labels).

Metrics
-------
field_extraction_rate   — fraction of schema fields that have a non-null value
field_accuracy          — fraction of extracted values that match ground truth
iterations_to_result    — average CoT iterations across runs
llm_call_count          — total LLM calls consumed
validation_pass_rate    — fraction of validation rules that PASS
schema_coverage         — fields discovered / fields in ground truth
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------


@dataclass
class BenchmarkMetrics:
    field_extraction_rate: float   # filled / total schema fields
    field_accuracy: float          # matching / compared
    schema_coverage: float         # discovered / ground-truth fields
    iterations_to_result: float    # avg iterations (from snapshots)
    llm_call_count: int
    validation_pass_rate: float    # PASS rules / total rules
    total_schema_fields: int
    filled_fields: int
    matching_fields: int
    compared_fields: int

    def as_dict(self) -> dict:
        return {
            "field_extraction_rate": round(self.field_extraction_rate, 4),
            "field_accuracy": round(self.field_accuracy, 4),
            "schema_coverage": round(self.schema_coverage, 4),
            "iterations_to_result": round(self.iterations_to_result, 2),
            "llm_call_count": self.llm_call_count,
            "validation_pass_rate": round(self.validation_pass_rate, 4),
            "total_schema_fields": self.total_schema_fields,
            "filled_fields": self.filled_fields,
            "matching_fields": self.matching_fields,
            "compared_fields": self.compared_fields,
        }


# ---------------------------------------------------------------------------
# Comparison helpers
# ---------------------------------------------------------------------------

def _normalise(value: Any) -> str:
    """Normalise a value for fuzzy comparison (strip, lower, remove punctuation)."""
    import re
    if value is None:
        return ""
    s = str(value).strip().lower()
    s = re.sub(r"[\s\.\-/]", "", s)
    return s


def _values_match(extracted: Any, ground_truth: Any) -> bool:
    """Return True if two field values are considered equivalent."""
    if extracted is None and ground_truth is None:
        return True
    if extracted is None or ground_truth is None:
        return False
    # List fields: check as sets of normalised strings
    if isinstance(ground_truth, list) and isinstance(extracted, list):
        gt_set = {_normalise(v) for v in ground_truth}
        ex_set = {_normalise(v) for v in extracted}
        return gt_set == ex_set
    return _normalise(extracted) == _normalise(ground_truth)


# ---------------------------------------------------------------------------
# Main metrics function
# ---------------------------------------------------------------------------

def compute_metrics(
    moon_result,                    # MoonResult from chain.py
    ground_truth: Dict[str, Any],  # flat {field_name: value} from v1 or human labels
) -> BenchmarkMetrics:
    """
    Compute all benchmark metrics for a single document run.

    Parameters
    ----------
    moon_result : MoonResult
        Output of MoonCoT.process().
    ground_truth : dict
        Reference extraction — flat {field_name: value}.

    Returns
    -------
    BenchmarkMetrics
    """
    from moon_cot.validators.schema_val import PASS

    extracted = moon_result.output_json
    schema = moon_result.schema
    iter_result = moon_result.iteration_result
    val_report = moon_result.validation_report

    # Field extraction rate
    total_fields = len(schema)
    filled = sum(1 for v in extracted.values() if v is not None)
    extraction_rate = filled / total_fields if total_fields else 0.0

    # Field accuracy (compare only fields present in ground truth)
    compared = 0
    matching = 0
    for name, gt_value in ground_truth.items():
        if gt_value is None:
            continue
        compared += 1
        ex_value = extracted.get(name)
        if _values_match(ex_value, gt_value):
            matching += 1
    accuracy = matching / compared if compared else 1.0

    # Schema coverage (how many GT fields are in our schema)
    schema_names = {fd.name for fd in schema}
    gt_names = {k for k, v in ground_truth.items() if v is not None}
    coverage = len(schema_names & gt_names) / len(gt_names) if gt_names else 1.0

    # Iterations
    iter_counts = [s.iteration for s in iter_result.snapshots if s.iteration > 0]
    avg_iters = max(iter_counts) if iter_counts else 0

    # Validation pass rate
    field_results = val_report.field_results
    pass_count = sum(1 for r in field_results if r.status == PASS)
    val_rate = pass_count / len(field_results) if field_results else 1.0

    return BenchmarkMetrics(
        field_extraction_rate=extraction_rate,
        field_accuracy=accuracy,
        schema_coverage=coverage,
        iterations_to_result=float(avg_iters),
        llm_call_count=iter_result.total_llm_calls,
        validation_pass_rate=val_rate,
        total_schema_fields=total_fields,
        filled_fields=filled,
        matching_fields=matching,
        compared_fields=compared,
    )
