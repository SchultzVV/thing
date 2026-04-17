"""
moon_cot/quantum/ibm_runner.py — IBM Quantum backend switcher.

Provides a PennyLane device connected to IBM Quantum hardware (or the Aer
simulator) for running the Grover circuit on real/simulated quantum hardware.

Authentication
--------------
Set the following environment variables:
  IBM_QUANTUM_TOKEN   — IBM Quantum API token (from quantum.cloud.ibm.com)
  IBM_QUANTUM_INSTANCE — IBM Cloud CRN instance string (optional for legacy)

Free tier notes
---------------
- Default free hardware: ibm_kyoto (127 qubits, NISQ)
- Free tier queue: 1-3 hours; use Sessions to batch circuits
- Recommended for dev: qiskit.aer (local Aer simulator, noise-free)
- Circuit limits: < 300 gates recommended for noise tolerance
- Monthly credits: ~10,000 execution credits

Backend selection priority
--------------------------
  1. Explicit `backend_name` argument
  2. IBM_QUANTUM_BACKEND env var
  3. config.yaml quantum.ibm_backend
  4. Fallback: "default.qubit" (local PennyLane simulator)

Usage
-----
from moon_cot.quantum.ibm_runner import make_ibm_device

dev = make_ibm_device("ibm_kyoto", wires=7)
"""
from __future__ import annotations

import os
from typing import Any, Optional

from moon_cot import get_config, logger


def make_ibm_device(
    backend_name: Optional[str] = None,
    wires: int = 4,
) -> Any:
    """
    Create a PennyLane device pointing at IBM Quantum hardware or simulator.

    Falls back to `default.qubit` if IBM token is not set or the backend
    is unavailable.

    Parameters
    ----------
    backend_name : str | None
        IBM backend name (e.g. "ibm_kyoto", "qiskit.aer").
        None → read from env / config / fallback.
    wires : int
        Number of qubits required.

    Returns
    -------
    pennylane Device
    """
    try:
        import pennylane as qml
    except ImportError:
        raise ImportError("PennyLane is required: pip install pennylane")

    cfg = get_config().get("quantum", {})
    token = os.environ.get("IBM_QUANTUM_TOKEN")
    instance = os.environ.get("IBM_QUANTUM_INSTANCE")

    resolved_backend = (
        backend_name
        or os.environ.get("IBM_QUANTUM_BACKEND")
        or cfg.get("ibm_backend", "ibm_kyoto")
    )

    # --- Local Aer simulator (no token needed) -------------------------
    if resolved_backend in ("qiskit.aer", "aer_simulator"):
        try:
            dev = qml.device("qiskit.aer", wires=wires)
            logger.info(f"[IBM] Using local Aer simulator (wires={wires})")
            return dev
        except Exception as exc:
            logger.warning(f"[IBM] Aer simulator unavailable: {exc} — falling back.")
            return _fallback(wires)

    # --- IBM Quantum hardware / hosted simulator ----------------------
    if not token:
        logger.warning(
            "[IBM] IBM_QUANTUM_TOKEN not set. "
            "Falling back to default.qubit (local simulator)."
        )
        return _fallback(wires)

    try:
        from qiskit_ibm_runtime import QiskitRuntimeService
        from pennylane_qiskit import QiskitDevice

        # Save account (no-op if already saved)
        save_kwargs: dict = {
            "channel": "ibm_quantum_platform",
            "token": token,
            "overwrite": False,
        }
        if instance:
            save_kwargs["instance"] = instance

        QiskitRuntimeService.save_account(**save_kwargs)
        service = QiskitRuntimeService(channel="ibm_quantum_platform", token=token)
        backend = service.backend(resolved_backend)

        dev = QiskitDevice(device="qiskit.remote", wires=wires, backend=backend)
        logger.info(
            f"[IBM] Connected to {resolved_backend} "
            f"(wires={wires}, status={backend.status().status_msg})"
        )
        return dev

    except Exception as exc:
        logger.warning(
            f"[IBM] Could not connect to {resolved_backend}: {exc} "
            "— falling back to default.qubit."
        )
        return _fallback(wires)


def _fallback(wires: int) -> Any:
    import pennylane as qml
    logger.info(f"[IBM] Using default.qubit fallback (wires={wires})")
    return qml.device("default.qubit", wires=wires)
