"""
moon_cot/quantum/grover.py — PennyLane Grover circuit for semantic oracle.

Implements Grover's amplitude amplification over the space of validation
states produced by ClassicalOracle.

Theory
------
Grover's algorithm searches an unstructured database of N = 2^n items for
M solutions in O(√(N/M)) oracle calls, vs O(N) classically.

Quantum chain-of-thought analogy
---------------------------------
Each basis state |x⟩ represents a possible "reasoning outcome" (a combination
of validation results).  Grover amplifies the amplitude of the valid state
|1111…⟩ (all validations passing) so that measuring the system collapses to
the correct extraction state with high probability.

Reference: Chen et al. 2025, arXiv:2505.04880
"Symbolic Analysis of Grover Search via Chain-of-Thought Reasoning"

n_qubits = number of validation rules = number of schema fields

Optimal Grover iterations: floor( π/4 · √(N/M) )
  where N = 2^n_qubits, M = number of target states (typically 1)

Usage
-----
from moon_cot.quantum.grover import GroverValidation

gv = GroverValidation(oracle)
result = gv.run()
print(result.top_state, result.probability)
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import numpy as np

from moon_cot import get_config, logger
from moon_cot.quantum.oracle import ClassicalOracle


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------


@dataclass
class GroverResult:
    """Output of a single Grover circuit execution."""

    probabilities: Dict[str, float]   # basis state string → probability
    top_state: str                     # most probable basis state (binary string)
    top_probability: float
    target_state: str                  # oracle target (binary string)
    target_probability: float
    n_qubits: int
    n_iterations: int
    device_name: str
    amplification_success: bool        # top_state == target_state


# ---------------------------------------------------------------------------
# Grover circuit
# ---------------------------------------------------------------------------


class GroverValidation:
    """
    PennyLane Grover circuit that amplifies the state marked by ClassicalOracle.

    Parameters
    ----------
    oracle : ClassicalOracle
        Provides the target bit string and n_qubits.
    n_iterations : int | str
        Number of Grover iterations.  "auto" → floor(π/4 · √(N/M)).
    device : str
        PennyLane device name ("default.qubit" | "qiskit.remote" | ...).
    """

    def __init__(
        self,
        oracle: ClassicalOracle,
        n_iterations: int | str | None = None,
        device: Optional[Any] = None,
    ) -> None:
        self._oracle = oracle
        self._n_qubits = oracle.n_qubits
        self._target = oracle.target_state   # List[int]

        # Resolve device
        if device is not None:
            self._dev = device
        else:
            cfg = get_config().get("quantum", {})
            dev_name = cfg.get("device", "default.qubit")
            self._dev = self._make_device(dev_name, self._n_qubits)

        # Resolve iterations
        if n_iterations is None:
            cfg = get_config().get("quantum", {})
            n_iterations = cfg.get("n_grover_iterations", "auto")
        self._n_iter = self._compute_iterations(n_iterations)

        logger.info(
            f"[Grover] n_qubits={self._n_qubits} "
            f"n_iter={self._n_iter} "
            f"target={''.join(str(b) for b in self._target)}"
        )

    # ------------------------------------------------------------------
    # Device factory
    # ------------------------------------------------------------------

    @staticmethod
    def _make_device(name: str, wires: int) -> Any:
        try:
            import pennylane as qml
        except ImportError:
            raise ImportError("PennyLane is required: pip install pennylane")

        if name == "default.qubit":
            return qml.device("default.qubit", wires=wires)

        # IBM / Qiskit backends delegated to ibm_runner
        from moon_cot.quantum.ibm_runner import make_ibm_device
        return make_ibm_device(name, wires)

    # ------------------------------------------------------------------
    # Iteration count
    # ------------------------------------------------------------------

    def _compute_iterations(self, n_iterations: int | str) -> int:
        if n_iterations != "auto":
            return int(n_iterations)
        if self._n_qubits == 0:
            return 0
        N = 2 ** self._n_qubits
        M = max(1, sum(self._target))   # number of marked states
        return max(1, math.floor(math.pi / 4 * math.sqrt(N / M)))

    # ------------------------------------------------------------------
    # Oracle gate (phase flip on target state)
    # ------------------------------------------------------------------

    def _apply_oracle(self) -> None:
        """Mark the target state with a phase flip using qml.FlipSign."""
        import pennylane as qml

        if not any(self._target):
            # Nothing to mark — do nothing
            return
        # qml.FlipSign marks the state corresponding to the given integer / bitstring
        # Convert bit list to integer (big-endian)
        target_int = int("".join(str(b) for b in self._target), 2)
        qml.FlipSign(target_int, wires=list(range(self._n_qubits)))

    # ------------------------------------------------------------------
    # Circuit
    # ------------------------------------------------------------------

    def _build_circuit(self):
        """Build and return a PennyLane QNode."""
        import pennylane as qml

        dev = self._dev
        n_qubits = self._n_qubits
        n_iter = self._n_iter

        @qml.qnode(dev)
        def circuit():
            # Initial uniform superposition
            for w in range(n_qubits):
                qml.Hadamard(wires=w)

            # Grover iterations
            for _ in range(n_iter):
                # Oracle: phase flip on target state
                if any(self._target):
                    target_int = int(
                        "".join(str(b) for b in self._target), 2
                    )
                    qml.FlipSign(target_int, wires=list(range(n_qubits)))

                # Diffuser (Grover operator = amplitude amplification)
                qml.templates.GroverOperator(wires=list(range(n_qubits)))

            return qml.probs(wires=list(range(n_qubits)))

        return circuit

    # ------------------------------------------------------------------
    # Run
    # ------------------------------------------------------------------

    def run(self) -> GroverResult:
        """
        Execute the Grover circuit and return a GroverResult.

        Returns
        -------
        GroverResult
        """
        if self._n_qubits == 0:
            return GroverResult(
                probabilities={},
                top_state="",
                top_probability=0.0,
                target_state="",
                target_probability=0.0,
                n_qubits=0,
                n_iterations=0,
                device_name=str(self._dev),
                amplification_success=False,
            )

        import pennylane as qml

        circuit = self._build_circuit()

        logger.info(
            f"[Grover] Running circuit on "
            f"{getattr(self._dev, 'name', str(self._dev))}…"
        )
        probs_array = circuit()

        N = 2 ** self._n_qubits
        probs_dict = {
            format(i, f"0{self._n_qubits}b"): float(probs_array[i])
            for i in range(N)
        }

        target_str = "".join(str(b) for b in self._target)
        # Most probable state
        top_state = max(probs_dict, key=probs_dict.get)
        top_prob = probs_dict[top_state]
        target_prob = probs_dict.get(target_str, 0.0)

        logger.info(
            f"[Grover] top_state={top_state} ({top_prob:.3%})  "
            f"target={target_str} ({target_prob:.3%})"
        )

        return GroverResult(
            probabilities=probs_dict,
            top_state=top_state,
            top_probability=top_prob,
            target_state=target_str,
            target_probability=target_prob,
            n_qubits=self._n_qubits,
            n_iterations=self._n_iter,
            device_name=getattr(self._dev, "name", str(self._dev)),
            amplification_success=(top_state == target_str),
        )
