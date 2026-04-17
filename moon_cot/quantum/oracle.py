"""
moon_cot/quantum/oracle.py — Classical validation function → phase oracle.

Bridges the classical Moon validation layer (moon_cot/validators/schema_val.py)
to a quantum phase-flip oracle suitable for Grover's amplitude amplification.

Theory
------
A Grover oracle is a unitary operator U_f that marks "solution" states by
flipping their phase:

    U_f |x⟩ = (-1)^f(x) |x⟩

where f(x) ∈ {0, 1}:
  f(x) = 1  → the state represents a VALID extraction  (marked)
  f(x) = 0  → the state represents an INVALID extraction (unmarked)

In this implementation each qubit corresponds to one validation rule
(schema field).  The oracle marks the state |1111…⟩ (all rules passing) as
the "target" solution state.

Semantic Oracle insight (Castillo & Mukkamala 2026, arXiv:2604.06571)
----------------------------------------------------------------------
The Moon schema validator acts as a *semantic oracle*: it encodes LLM-driven
validation logic (type checks, regex format, required-field presence) as a
deterministic boolean function over the extraction state space.

Usage
-----
from moon_cot.quantum.oracle import ClassicalOracle

oracle = ClassicalOracle(schema, running_json)
bit_vector = oracle.evaluate()   # [1, 0, 1, 1, ...] per rule
is_valid   = oracle.accepts()    # True iff all required rules pass
"""
from __future__ import annotations

from typing import List

from moon_cot.core.schema_discovery import FieldDef
from moon_cot.validators.schema_val import ValidationReport, validate


class ClassicalOracle:
    """
    Wraps the schema validator as a classical boolean oracle.

    Each position in the bit vector corresponds to one FieldDef in the schema.
    Position i = 1 if the field at schema[i] has PASS status.
    """

    def __init__(
        self,
        schema: List[FieldDef],
        running_json: dict,
    ) -> None:
        self._schema = schema
        self._running_json = running_json
        self._report: ValidationReport | None = None

    # ------------------------------------------------------------------
    # Core evaluation
    # ------------------------------------------------------------------

    def _get_report(self) -> ValidationReport:
        if self._report is None:
            self._report = validate(self._running_json, self._schema)
        return self._report

    def evaluate(self) -> List[int]:
        """
        Run the validator and return a binary bit vector aligned to schema order.

        Returns
        -------
        List[int]  — length == len(schema), each value 0 or 1.
        1 = field validation PASSES  0 = FAIL / WARN / SKIP
        """
        report = self._get_report()
        return report.to_bit_vector(self._schema)

    def accepts(self) -> bool:
        """
        True if ALL required fields pass (the "solution" state from Grover's
        perspective — f(x) = 1).
        """
        return self._get_report().required_passed

    @property
    def n_qubits(self) -> int:
        """Number of qubits needed = number of fields in schema."""
        return len(self._schema)

    @property
    def target_state(self) -> List[int]:
        """
        Target bit string for the Grover oracle to amplify.
        In the ideal case (valid extraction) this is all-ones.
        In practice the oracle marks whichever bits currently evaluate to 1.
        """
        return self.evaluate()

    def summary(self) -> str:
        report = self._get_report()
        bits = self.evaluate()
        lines = [
            f"Oracle: {sum(bits)}/{len(bits)} bits = 1  "
            f"(accepts={self.accepts()}, score={report.score:.2%})"
        ]
        for fd, bit in zip(self._schema, bits):
            marker = "✓" if bit else "✗"
            lines.append(f"  {marker} {fd.name}")
        return "\n".join(lines)
