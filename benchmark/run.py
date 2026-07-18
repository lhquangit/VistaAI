"""Benchmark harness — so sánh standard RAG vs SAG-extended trên cùng bộ câu hỏi.

Usage:
    python -m benchmark.run --config both --mock            # chạy trên mock (C2/C3)
    python -m benchmark.run --config both                   # gọi clause_layer thật (C6)
    python -m benchmark.run --config both --mock --out benchmark/reports

Cách A: cả hai cấu hình gọi cùng /ask, khác nhau tham số mode.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import yaml

from . import client
from .metrics import PER_QUESTION, conflict_pair, conflict_prf, score

MODES = {"standard": ["standard"], "extended": ["extended"], "both": ["standard", "extended"]}


def load_questions(path: Path) -> list[dict[str, Any]]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def run_mode(questions: list[dict[str, Any]], mode: str, *, mock: bool) -> dict[str, Any]:
    rows, conflict_pairs = [], []
    for q in questions:
        resp = client.ask(q["question"], q["as_of_date"], mode, mock=mock, qid=q["id"])
        rows.append(score(resp, q["gold"]))
        cp = conflict_pair(resp, q["gold"])
        if cp is not None:
            conflict_pairs.append(cp)
    return {"rows": rows, "conflict": conflict_prf(conflict_pairs)}


def aggregate(rows: list[dict[str, Any]]) -> dict[str, float | None]:
    """Bool → accuracy; float → mean; None bỏ qua."""
    out: dict[str, float | None] = {}
    for metric in PER_QUESTION:
        vals = [r[metric] for r in rows if r[metric] is not None]
        out[metric] = sum(float(v) for v in vals) / len(vals) if vals else None
    return out


def _cell(v: float | None) -> str:
    return "  n/a  " if v is None else f"{v * 100:6.1f}%"


def render(results: dict[str, dict[str, Any]]) -> str:
    modes = list(results)
    agg = {m: aggregate(results[m]["rows"]) for m in modes}
    header = f"{'Metric':<22}" + "".join(f"{m:>12}" for m in modes)
    lines = [header, "-" * len(header)]
    for metric in PER_QUESTION:
        lines.append(f"{metric:<22}" + "".join(f"{_cell(agg[m][metric]):>12}" for m in modes))
    lines.append("-" * len(header))
    for k in ("precision", "recall", "f1"):
        lines.append(f"{'conflict_' + k:<22}" + "".join(
            f"{results[m]['conflict'][k] * 100:6.1f}%".rjust(12) for m in modes))
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", choices=list(MODES), default="both")
    ap.add_argument("--questions", type=Path, default=Path(__file__).parent / "questions.yaml")
    ap.add_argument("--mock", action="store_true", help="đọc mocks/ thay vì gọi API thật")
    ap.add_argument("--out", type=Path, help="thư mục ghi báo cáo markdown")
    args = ap.parse_args()

    questions = load_questions(args.questions)
    results = {mode: run_mode(questions, mode, mock=args.mock) for mode in MODES[args.config]}

    table = render(results)
    print(f"\nBenchmark ({'MOCK' if args.mock else 'LIVE'}) — {len(questions)} câu\n")
    print(table)
    print()

    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        report = (f"# Benchmark report ({'mock' if args.mock else 'live'})\n\n"
                  f"{len(questions)} câu · cấu hình: {args.config}\n\n```\n{table}\n```\n")
        (args.out / "benchmark.md").write_text(report, encoding="utf-8")
        print(f"→ đã ghi {args.out / 'benchmark.md'}")


if __name__ == "__main__":
    main()
