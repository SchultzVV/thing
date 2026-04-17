"""
tests/test_oracle.py — Unit tests for the quantum oracle and Grover circuit.
"""
from __future__ import annotations

import pytest

from moon_cot.core.schema_discovery import FieldDef
from moon_cot.quantum.oracle import ClassicalOracle


SCHEMA = [
    FieldDef(name="f1", description="Field 1", required=True),
    FieldDef(name="f2", description="Field 2", required=True),
    FieldDef(name="f3", description="Field 3", required=False),
]


def _rj(f1=None, f2=None, f3=None) -> dict:
    return {"campos": {
        "f1": {"value": f1},
        "f2": {"value": f2},
        "f3": {"value": f3},
    }}


# ---------------------------------------------------------------------------
# evaluate()
# ---------------------------------------------------------------------------

def test_evaluate_all_pass():
    oracle = ClassicalOracle(SCHEMA, _rj("v", "v", "v"))
    bv = oracle.evaluate()
    assert bv == [1, 1, 1]


def test_evaluate_missing_required():
    oracle = ClassicalOracle(SCHEMA, _rj(f1=None, f2="v"))
    bv = oracle.evaluate()
    assert bv[0] == 0  # f1 missing → FAIL → 0
    assert bv[1] == 1  # f2 present → PASS → 1


def test_evaluate_missing_optional():
    oracle = ClassicalOracle(SCHEMA, _rj("v", "v", None))
    bv = oracle.evaluate()
    assert bv[0] == 1
    assert bv[1] == 1
    assert bv[2] == 0  # optional absent → SKIP → 0


# ---------------------------------------------------------------------------
# accepts()
# ---------------------------------------------------------------------------

def test_accepts_all_required_present():
    oracle = ClassicalOracle(SCHEMA, _rj("v", "v"))
    assert oracle.accepts() is True


def test_not_accepts_missing_required():
    oracle = ClassicalOracle(SCHEMA, _rj(f1=None, f2="v"))
    assert oracle.accepts() is False


# ---------------------------------------------------------------------------
# n_qubits
# ---------------------------------------------------------------------------

def test_n_qubits_equals_schema_length():
    oracle = ClassicalOracle(SCHEMA, _rj())
    assert oracle.n_qubits == 3


# ---------------------------------------------------------------------------
# Grover circuit (noiseless simulator)
# ---------------------------------------------------------------------------

def test_grover_amplifies_target():
    pytest.importorskip("pennylane")
    from moon_cot.quantum.grover import GroverValidation

    oracle = ClassicalOracle(SCHEMA, _rj("v", "v", "v"))
    gv = GroverValidation(oracle)
    result = gv.run()

    # Target state should have highest (or very high) probability
    assert result.target_probability > 0.5
    # With 3 qubits and 1 marked state:
    # optimal 2 iterations should give ~97% probability
    assert result.n_iterations >= 1


def test_grover_zero_qubits_returns_empty():
    pytest.importorskip("pennylane")
    from moon_cot.quantum.grover import GroverValidation

    oracle = ClassicalOracle([], {})
    gv = GroverValidation(oracle)
    result = gv.run()
    assert result.n_qubits == 0
    assert result.probabilities == {}
