"""
tests/test_validator.py — Unit tests for the schema validator.
"""
from __future__ import annotations

import pytest

from moon_cot.core.schema_discovery import FieldDef
from moon_cot.validators.schema_val import (
    FAIL, PASS, SKIP, WARN,
    ValidationReport,
    validate,
)

SCHEMA = [
    FieldDef(name="doc.cnpj",  description="CNPJ",  required=True,
             regex_hint=r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}"),
    FieldDef(name="doc.date",  description="Date",  required=True,  field_type="date"),
    FieldDef(name="doc.area",  description="Area",  required=False, field_type="float"),
    FieldDef(name="doc.name",  description="Name",  required=False),
]


def _make_rj(campos: dict) -> dict:
    return {"campos": {k: {"value": v} for k, v in campos.items()}}


# ---------------------------------------------------------------------------
# All pass
# ---------------------------------------------------------------------------

def test_all_pass():
    rj = _make_rj({
        "doc.cnpj": "12.345.678/0001-90",
        "doc.date": "01/01/2024",
        "doc.area": "120.5",
        "doc.name": "Empresa XYZ",
    })
    report = validate(rj, SCHEMA)
    assert report.passed
    assert report.score == 1.0


# ---------------------------------------------------------------------------
# Required field missing → FAIL
# ---------------------------------------------------------------------------

def test_required_field_missing():
    rj = _make_rj({"doc.cnpj": None, "doc.date": "01/01/2024"})
    report = validate(rj, SCHEMA)
    failures = [r for r in report.field_results if r.status == FAIL and r.field_name == "doc.cnpj"]
    assert len(failures) == 1
    assert not report.passed


# ---------------------------------------------------------------------------
# Type validation
# ---------------------------------------------------------------------------

def test_invalid_float_warns():
    rj = _make_rj({
        "doc.cnpj": "12.345.678/0001-90",
        "doc.date": "01/01/2024",
        "doc.area": "not-a-number",
    })
    report = validate(rj, SCHEMA)
    area_result = next(r for r in report.field_results if r.field_name == "doc.area")
    assert area_result.status == WARN


def test_invalid_date_warns():
    rj = _make_rj({
        "doc.cnpj": "12.345.678/0001-90",
        "doc.date": "not-a-date",
    })
    report = validate(rj, SCHEMA)
    date_result = next(r for r in report.field_results if r.field_name == "doc.date")
    assert date_result.status == WARN


# ---------------------------------------------------------------------------
# Regex format check
# ---------------------------------------------------------------------------

def test_regex_mismatch_warns():
    rj = _make_rj({
        "doc.cnpj": "bad-cnpj-format",
        "doc.date": "01/01/2024",
    })
    report = validate(rj, SCHEMA)
    cnpj_result = next(r for r in report.field_results if r.field_name == "doc.cnpj")
    assert cnpj_result.status == WARN


# ---------------------------------------------------------------------------
# bit_vector
# ---------------------------------------------------------------------------

def test_bit_vector_alignment():
    rj = _make_rj({
        "doc.cnpj": "12.345.678/0001-90",
        "doc.date": "01/01/2024",
        "doc.area": "50.0",
        "doc.name": "X",
    })
    report = validate(rj, SCHEMA)
    bv = report.to_bit_vector(SCHEMA)
    assert len(bv) == len(SCHEMA)
    # All pass → all 1s
    assert all(b == 1 for b in bv)


# ---------------------------------------------------------------------------
# Optional field absent → SKIP (not FAIL)
# ---------------------------------------------------------------------------

def test_optional_absent_is_skip():
    rj = _make_rj({
        "doc.cnpj": "12.345.678/0001-90",
        "doc.date": "01/01/2024",
        # doc.area and doc.name absent
    })
    report = validate(rj, SCHEMA)
    skip_results = [r for r in report.field_results if r.status == SKIP]
    assert len(skip_results) == 2
