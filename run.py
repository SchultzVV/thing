#!/usr/bin/env python3
"""
run.py — Moon v2 CLI entry point.

Usage
-----
# Process a single PDF with the default LLM backend (from config.yaml)
python run.py --pdf path/to/document.pdf

# Use Ollama explicitly with a specific model
python run.py --pdf form.pdf --backend ollama --model llama3.3

# Use Gemini
python run.py --pdf form.pdf --backend gemini

# Provide a seed schema (hybrid mode)
python run.py --pdf form.pdf --seed-schema seed.json

# Write output to file
python run.py --pdf form.pdf --out result.json

# Run benchmark against Moon v1
python run.py --benchmark --v1-output dataprep/output/ --pdfs dataprep/inbox/

# Quantum oracle validation (requires pennylane)
python run.py --pdf form.pdf --quantum
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def cmd_process(args) -> None:
    """Single-PDF extraction mode."""
    from moon_cot.core.chain import MoonCoT
    from moon_cot.core.schema_discovery import FieldDef
    from moon_cot.llm.factory import build_adapter

    if args.model:
        os.environ["OLLAMA_MODEL"] = args.model

    adapter = build_adapter(args.backend)

    seed_schema = None
    if args.seed_schema:
        raw = json.loads(Path(args.seed_schema).read_text(encoding="utf-8"))
        seed_schema = [FieldDef(**f) for f in raw]

    cot = MoonCoT(
        adapter=adapter,
        seed_schema=seed_schema,
        max_iter=args.max_iter,
    )
    result = cot.process(args.pdf)

    report = result.to_report()

    outfile = args.out or (Path(args.pdf).stem + "_moon.json")
    Path(outfile).write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Output: {outfile}")
    print(f"Fields: {result.iteration_result.filled_count}/{len(result.schema)}")
    print(f"Valid : {result.validation_report.passed} (score={result.validation_report.score:.1%})")
    print(f"LLM calls: {result.iteration_result.total_llm_calls}")

    if args.quantum:
        cmd_quantum_report(result)


def cmd_benchmark(args) -> None:
    """Benchmark mode."""
    from moon_cot.benchmark.runner import run

    run(
        v1_output_dir=Path(args.v1_output),
        pdfs_dir=Path(args.pdfs),
        backend=args.backend,
        output_path=Path(args.out) if args.out else None,
        max_docs=args.max_docs,
    )


def cmd_quantum_report(result) -> None:
    """Print quantum oracle summary for an already-processed result."""
    from moon_cot.quantum.oracle import ClassicalOracle
    from moon_cot.quantum.grover import GroverValidation

    oracle = ClassicalOracle(result.schema, result.iteration_result.running_json)
    print("\n" + oracle.summary())

    print("\nRunning Grover circuit (default.qubit)…")
    gv = GroverValidation(oracle)
    gr = gv.run()
    print(f"  Target state  : {gr.target_state}")
    print(f"  Top state     : {gr.top_state} ({gr.top_probability:.2%})")
    print(f"  Iterations    : {gr.n_iterations}")
    print(f"  Amplification : {'SUCCESS' if gr.amplification_success else 'PARTIAL'}")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="moon",
        description="Moon v2 — Generic chain-of-thought PDF → JSON extractor",
    )
    sub = parser.add_subparsers(dest="cmd")

    # --- process ---
    p = sub.add_parser("process", help="Extract structured JSON from a PDF")
    p.add_argument("--pdf", required=True, help="Input PDF path")
    p.add_argument("--backend", default=None, choices=["ollama", "gemini"])
    p.add_argument("--model", default=None, help="LLM model name (e.g. llama3.3)")
    p.add_argument("--seed-schema", default=None, metavar="FILE",
                   help="JSON file with seed FieldDef list")
    p.add_argument("--max-iter", type=int, default=None)
    p.add_argument("--out", default=None, help="Output JSON file")
    p.add_argument("--quantum", action="store_true",
                   help="Run quantum oracle validation after extraction")

    # --- benchmark ---
    b = sub.add_parser("benchmark", help="Compare Moon v2 vs Moon v1 outputs")
    b.add_argument("--v1-output", required=True, metavar="DIR")
    b.add_argument("--pdfs", required=True, metavar="DIR")
    b.add_argument("--backend", default="ollama", choices=["ollama", "gemini"])
    b.add_argument("--out", default=None, metavar="FILE")
    b.add_argument("--max-docs", type=int, default=None)

    # --- Allow calling without subcommand (defaults to process) ---
    parser.add_argument("--pdf", default=None)
    parser.add_argument("--backend", default=None, choices=["ollama", "gemini"])
    parser.add_argument("--model", default=None)
    parser.add_argument("--seed-schema", default=None, metavar="FILE")
    parser.add_argument("--max-iter", type=int, default=None)
    parser.add_argument("--out", default=None)
    parser.add_argument("--quantum", action="store_true")
    parser.add_argument("--benchmark", action="store_true")
    parser.add_argument("--v1-output", default=None, metavar="DIR")
    parser.add_argument("--pdfs", default=None, metavar="DIR")
    parser.add_argument("--max-docs", type=int, default=None)

    args = parser.parse_args()

    if args.cmd == "process" or (args.cmd is None and args.pdf):
        cmd_process(args)
    elif args.cmd == "benchmark" or args.benchmark:
        if not args.v1_output or not args.pdfs:
            parser.error("--benchmark requires --v1-output and --pdfs")
        cmd_benchmark(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
