"""
moon_cot/benchmark/runner.py — Compare Moon v1 (dataprep) vs Moon v2 outputs.

CLI usage
---------
python -m moon_cot.benchmark.runner \\
    --v1-output  /path/to/dataprep/output/ \\
    --pdfs       /path/to/dataprep/inbox/  \\
    --backend    ollama                     \\
    --out        benchmark_result.json

The runner:
  1. Loads existing Moon v1 JSON outputs as ground truth.
  2. Finds the corresponding PDFs in the inbox directory.
  3. Runs each PDF through MoonCoT (Moon v2).
  4. Computes BenchmarkMetrics per document.
  5. Aggregates and prints a comparison table.
  6. Writes a JSON report.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from moon_cot import logger
from moon_cot.benchmark.metrics import BenchmarkMetrics, compute_metrics
from moon_cot.core.chain import MoonCoT, MoonResult
from moon_cot.llm.factory import build_adapter

# ---------------------------------------------------------------------------
# Ground-truth loader (Moon v1 output format)
# ---------------------------------------------------------------------------

def _load_v1_ground_truth(output_dir: Path) -> Dict[str, Dict[str, Any]]:
    """
    Load all Moon v1 JSON outputs from a directory.

    Returns dict: {stem_name: flat_fields_dict}
    """
    ground_truths: Dict[str, Dict[str, Any]] = {}

    for json_file in sorted(output_dir.glob("*.json")):
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning(f"[Benchmark] Skipping {json_file.name}: {exc}")
            continue

        # Moon v1 stores: {"campos": {name: {value, source, ...}}}
        if "campos" in data:
            flat = {
                name: entry.get("value")
                for name, entry in data["campos"].items()
                if isinstance(entry, dict)
            }
            ground_truths[json_file.stem] = flat
        else:
            # May already be a flat dict
            ground_truths[json_file.stem] = data

    return ground_truths


def _find_pdf(pdfs_dir: Path, stem: str) -> Optional[Path]:
    """Try to find a PDF matching the ground-truth stem name."""
    for candidate in pdfs_dir.glob("**/*.pdf"):
        if candidate.stem == stem or stem in candidate.stem:
            return candidate
    return None


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------

def _aggregate(metrics_list: List[BenchmarkMetrics]) -> Dict[str, Any]:
    if not metrics_list:
        return {}
    n = len(metrics_list)
    return {
        "documents": n,
        "avg_field_extraction_rate": round(
            sum(m.field_extraction_rate for m in metrics_list) / n, 4
        ),
        "avg_field_accuracy": round(
            sum(m.field_accuracy for m in metrics_list) / n, 4
        ),
        "avg_schema_coverage": round(
            sum(m.schema_coverage for m in metrics_list) / n, 4
        ),
        "avg_iterations": round(
            sum(m.iterations_to_result for m in metrics_list) / n, 2
        ),
        "total_llm_calls": sum(m.llm_call_count for m in metrics_list),
        "avg_validation_pass_rate": round(
            sum(m.validation_pass_rate for m in metrics_list) / n, 4
        ),
    }


# ---------------------------------------------------------------------------
# Markdown table
# ---------------------------------------------------------------------------

_ROW_FMT = "| {doc:<30} | {extr:>6} | {acc:>6} | {cov:>6} | {iters:>5} | {llm:>4} | {val:>6} |"
_HEADER = (
    "| Document                       | Extr%  |  Acc%  |  Cov%  | Iters |  LLM |  Val%  |\n"
    "|--------------------------------|--------|--------|--------|-------|------|--------|"
)


def _print_table(rows: List[Dict[str, Any]]) -> None:
    print("\n" + _HEADER)
    for r in rows:
        print(_ROW_FMT.format(
            doc=r["doc"][:30],
            extr=f"{r['extraction_rate']*100:.1f}",
            acc=f"{r['accuracy']*100:.1f}",
            cov=f"{r['schema_coverage']*100:.1f}",
            iters=r["iterations"],
            llm=r["llm_calls"],
            val=f"{r['validation_pass_rate']*100:.1f}",
        ))
    print()


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def run(
    v1_output_dir: Path,
    pdfs_dir: Path,
    backend: str = "ollama",
    output_path: Optional[Path] = None,
    max_docs: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Run the full benchmark and return the results dict.

    Parameters
    ----------
    v1_output_dir : Path
        Directory containing Moon v1 JSON output files.
    pdfs_dir : Path
        Directory containing source PDF files.
    backend : str
        LLM backend name ("ollama" | "gemini").
    output_path : Path | None
        If set, write JSON report to this file.
    max_docs : int | None
        Limit for testing (process only first N documents).

    Returns
    -------
    dict — full benchmark report
    """
    logger.info(f"[Benchmark] Loading v1 ground truths from {v1_output_dir}")
    ground_truths = _load_v1_ground_truth(v1_output_dir)
    logger.info(f"[Benchmark] Found {len(ground_truths)} v1 documents.")

    adapter = build_adapter(backend)
    cot = MoonCoT(adapter=adapter)

    all_metrics: List[BenchmarkMetrics] = []
    table_rows: List[Dict[str, Any]] = []
    per_doc: Dict[str, Any] = {}

    stems = list(ground_truths.keys())
    if max_docs:
        stems = stems[:max_docs]

    for stem in stems:
        gt = ground_truths[stem]
        pdf = _find_pdf(pdfs_dir, stem)

        if pdf is None:
            logger.warning(f"[Benchmark] PDF not found for '{stem}' — skipping.")
            continue

        logger.info(f"[Benchmark] Processing {pdf.name}…")
        try:
            result: MoonResult = cot.process(pdf)
        except Exception as exc:
            logger.error(f"[Benchmark] Error processing {pdf.name}: {exc}")
            continue

        m = compute_metrics(result, gt)
        all_metrics.append(m)
        per_doc[stem] = m.as_dict()

        table_rows.append({
            "doc": stem,
            "extraction_rate": m.field_extraction_rate,
            "accuracy": m.field_accuracy,
            "schema_coverage": m.schema_coverage,
            "iterations": m.iterations_to_result,
            "llm_calls": m.llm_call_count,
            "validation_pass_rate": m.validation_pass_rate,
        })

        logger.info(
            f"  → Extr={m.field_extraction_rate:.1%} "
            f"Acc={m.field_accuracy:.1%} "
            f"LLM={m.llm_call_count}"
        )

    agg = _aggregate(all_metrics)
    _print_table(table_rows)
    print("AGGREGATE:", json.dumps(agg, indent=2))

    report = {"aggregate": agg, "per_document": per_doc}

    if output_path:
        output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False))
        logger.info(f"[Benchmark] Report written to {output_path}")

    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Moon v2 benchmark — compare against Moon v1 outputs."
    )
    parser.add_argument(
        "--v1-output", required=True, metavar="DIR",
        help="Directory containing Moon v1 JSON outputs (ground truth).",
    )
    parser.add_argument(
        "--pdfs", required=True, metavar="DIR",
        help="Directory containing source PDF files.",
    )
    parser.add_argument(
        "--backend", default="ollama",
        choices=["ollama", "gemini"],
        help="LLM backend to use for Moon v2 (default: ollama).",
    )
    parser.add_argument(
        "--out", metavar="FILE",
        help="Write JSON benchmark report to this file.",
    )
    parser.add_argument(
        "--max-docs", type=int, default=None,
        help="Limit to first N documents (for quick testing).",
    )
    args = parser.parse_args()

    run(
        v1_output_dir=Path(args.v1_output),
        pdfs_dir=Path(args.pdfs),
        backend=args.backend,
        output_path=Path(args.out) if args.out else None,
        max_docs=args.max_docs,
    )


if __name__ == "__main__":
    main()
