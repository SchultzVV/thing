## Abstract

**Moon: A Semantic Chain-of-Thought Framework for Structured Information Extraction from PDF Documents, with a Quantum Oracle Extension**

*April 2026*

---

Modern regulatory and licensing workflows demand reliable, auditable extraction of structured data from heterogeneous PDF documents — scanned forms, tables, and mixed-format records. We present **Moon**, a multi-stage extraction system that applies chain-of-thought (CoT) reasoning to transform unstructured PDF content into validated, schema-conformant JSON.

Moon operates through five ordered layers: (1) **text acquisition** via PyMuPDF with per-page Tesseract OCR fallback; (2) **schema inference**, where a large language model (LLM) discovers or extends a seed field schema from the document's content; (3) **deterministic pre-fill** using domain-agnostic regex patterns for high-confidence fields; (4) a **self-refining iterative loop** of up to five LLM calls, implementing the Self-Refine (Madaan et al. 2023) and Reflexion (Shinn et al. 2023) patterns with explicit guardrails — stopping on no-progress, field-count regression, or consecutive parse failures; and (5) **schema validation**, where each extracted field is checked for type conformance, regex format, and required-field presence, yielding a binary acceptance signal.

We then draw a formal analogy between the classical validation layer and a **quantum phase oracle**, enabling the Moon validation function to be directly embedded into a Grover amplitude amplification circuit. Each schema field corresponds to one qubit; the oracle marks the state |1…1⟩ (all fields valid) by phase flip ($U_f|x\rangle = (-1)^{f(x)}|x\rangle$). Grover's algorithm amplifies this marked state in $O(\sqrt{N/M})$ oracle calls, where $N = 2^n$ and $M$ is the number of valid extraction states. Implemented in PennyLane with support for both noiseless simulation (`default.qubit`) and IBM Quantum hardware (`ibm_kyoto`, free tier), this constitutes what we term a **semantic oracle** — a quantum gate whose marking function is defined not by a classical Boolean circuit but by learned, LLM-driven validation logic.

This quantum chain-of-thought (Q-CoT) formulation treats multiple reasoning paths as a superposition of document interpretation states; measurement collapses to the most valid extraction — a structure reminiscent of how quantum computers use oracle-guided interference to solve search problems, and analogous to how neural activity in biological systems collapses from superposition-like multi-hypothesis states to a single percept.

We benchmark Moon v2 against Moon v1 (the existing dataprep pipeline, limited to ten Brazilian environmental document types) on extraction rate, field accuracy, LLM call efficiency, and validation pass rate. Moon v2's adapter-based LLM backend (Ollama/Gemini), auto-discovered schema, and generic CoT loop generalise to arbitrary PDF form types without code changes.

**Keywords:** chain-of-thought prompting, structured information extraction, PDF processing, LLM validation, quantum oracle, Grover's algorithm, PennyLane, semantic oracle, amplitude amplification, Brazilian environmental licensing
