# Moon — Foundational Paper Index

Curated reading list for the Moon project: chain-of-thought reasoning,
iterative self-refinement, PDF extraction benchmarks, and quantum oracle theory.
Organised by relevance tier and topic.

---

## Tier 1 — Core CoT Reasoning

| # | Title | Authors | arXiv | Key Relevance |
|---|-------|---------|-------|---------------|
| 1 | Chain-of-Thought Prompting Elicits Reasoning in Large Language Models | Wei et al. | [2201.11903](https://arxiv.org/abs/2201.11903) | Foundation of step-by-step reasoning; Moon's iteration loop directly implements this |
| 2 | Self-Consistency Improves Chain of Thought Reasoning in Language Models | Wang et al. | [2203.11171](https://arxiv.org/abs/2203.11171) | Multi-pass sampling + majority vote → Moon's multi-iteration consensus |
| 3 | Tree of Thoughts: Deliberate Problem Solving with LLMs | Yao et al. | [2305.10601](https://arxiv.org/abs/2305.10601) | Tree search over reasoning paths; inspires Moon's branch-and-verify extraction |
| 4 | ReAct: Synergizing Reasoning and Acting in Language Models | Yao et al. | [2210.03629](https://arxiv.org/abs/2210.03629) | Thought → Action → Observation loop; Moon's extract–validate–refill cycle mirrors ReAct |

---

## Tier 2 — Iterative Self-Refinement & Verbal RL

| # | Title | Authors | arXiv | Key Relevance |
|---|-------|---------|-------|---------------|
| 5 | Self-Refine: Iterative Refinement with Self-Feedback | Madaan et al. | [2303.17651](https://arxiv.org/abs/2303.17651) | Single LLM generates, critiques, and refines → Moon's verify+fill prompt pattern |
| 6 | Reflexion: Language Agents with Verbal Reinforcement Learning | Shinn et al. | [2303.11366](https://arxiv.org/abs/2303.11366) | Verbal reflection on failures; Moon's "field improved" feedback implements this without weight updates |
| 7 | REFINER: Reasoning Feedback on Intermediate Representations | Paul et al. | [2304.01904](https://arxiv.org/abs/2304.01904) | Critic model validates intermediate reasoning steps → Moon's schema_val.py layer |

---

## Tier 3 — Document / PDF Extraction Pipelines

| # | Title | Authors | arXiv | Key Relevance |
|---|-------|---------|-------|---------------|
| 8 | HARMON-E: Hierarchical Agentic Reasoning for Multimodal Oncology Notes | Gupta et al. | [2512.19864](https://arxiv.org/abs/2512.19864) | Hierarchical extraction from medical PDFs; F1=0.93 on 103 clinical variables; closest architectural parallel to Moon |
| 9 | ExtractBench: Benchmark for Complex Structured Extraction | Ferguson et al. | [2602.12247](https://arxiv.org/abs/2602.12247) | Schema-aware evaluation methodology; Moon benchmark follows this scoring approach |
| 10 | LLM-based Schema-Guided Extraction and Validation | Castillo & Mukkamala | [2604.06571](https://arxiv.org/abs/2604.06571) | Validator-guided repair loop; explicitly calls the validator a "semantic oracle" |

---

## Tier 4 — Quantum Oracle & Grover Theory

| # | Title | Authors | arXiv | Key Relevance |
|---|-------|---------|-------|---------------|
| 11 | Symbolic Analysis of Grover Search via Chain-of-Thought + Quantum Tokenization | Chen et al. | [2505.04880](https://arxiv.org/abs/2505.04880) | Direct bridge: CoT reasoning applied to understanding and verifying Grover circuits |
| 12 | A fast quantum mechanical algorithm for database search (Grover's original) | Grover | STOC 1996 | Foundational: O(√N) oracle-query search algorithm |
| 13 | Automated Quantum Oracle Synthesis for Grover's Algorithm | Roetteler et al. | [2404.xxxxx](https://arxiv.org/abs/2404) | Turning classical boolean functions → reversible quantum circuits |
| 14 | Optimization of a Quantum Subset Sum Oracle | various | arXiv | Gate/qubit reduction in practical oracle circuits; relevant for IBM free-tier limits |
| 15 | Quantum Machine Learning | Biamonte et al. | [1611.09347](https://arxiv.org/abs/1611.09347) | Background: quantum speedups for ML tasks; hybrid classical–quantum systems |

---

## Tier 5 — Quantum-Inspired & Quantum Neuroscience

| # | Title | Authors | Source | Key Relevance |
|---|-------|---------|--------|---------------|
| 16 | Quantum Approaches to Consciousness | Penrose-Hameroff | Cambridge | Orchestrated objective reduction; quantum collapse in microtubules → biological CoT analogy |
| 17 | Quantum-Inspired ML via Tensor Networks | Stoudenmire & Schwab | [1605.05775](https://arxiv.org/abs/1605.05775) | Hilbert-space geometry for document embeddings |
| 18 | Quantum Computing: An Applied Approach | Hidary | Springer 2021 | Practical Qiskit / PennyLane reference; free-tier IBM workflows |

---

## Recommended Reading Order for Moon Project

```
Phase A (Classical CoT foundations)
  1 → 2 → 4 → 5 → 6

Phase B (PDF extraction context)
  8 → 10 → 9

Phase C (Quantum theory)
  12 → 11 → 13

Phase D (Integration)
  7 → 3 → 14 → 15
```

---

## Quick-reference: Moon component → paper mapping

| Moon Component | Primary Paper |
|---|---|
| `iteration.py` iter loop | Wei et al. 2201.11903 |
| `iteration.py` verify+fill prompt | Madaan et al. 2303.17651 |
| `iteration.py` snapshot memory | Shinn et al. 2303.11366 |
| `core/chain.py` ReAct-style loop | Yao et al. 2210.03629 |
| `benchmark/metrics.py` | Ferguson et al. 2602.12247 |
| `quantum/oracle.py` | Castillo & Mukkamala 2604.06571 |
| `quantum/grover.py` | Chen et al. 2505.04880, Grover 1996 |
