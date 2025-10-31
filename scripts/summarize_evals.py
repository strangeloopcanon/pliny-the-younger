#!/usr/bin/env python3
"""Summarize evaluation results into CSV and Markdown.

Usage:
  python scripts/summarize_evals.py --suite galaxy-large --output-root runs/evals
"""
import argparse
import csv
import glob
import json
import os
from typing import Dict, List


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--suite", required=True, help="Suite name used when running evals")
    ap.add_argument("--output-root", default=os.path.join("runs", "evals"))
    ap.add_argument("--out-csv", default=None, help="Override CSV output path")
    ap.add_argument("--out-md", default=None, help="Override Markdown output path")
    return ap.parse_args()


def load_results(root: str, suite: str) -> List[Dict]:
    pattern = os.path.join(root, suite, "**", "*.json")
    files = glob.glob(pattern, recursive=True)
    results: List[Dict] = []
    for path in files:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                results.append(json.load(fh))
        except Exception:
            continue
    return results


def count_nodes(dag_path: str) -> int:
    try:
        with open(dag_path, "r", encoding="utf-8") as fh:
            j = json.load(fh)
        return len(j.get("nodes", []))
    except Exception:
        return 0


def write_csv(rows: List[Dict], out_path: str) -> None:
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fieldnames = [
        "suite",
        "provider",
        "model",
        "dag",
        "nodes",
        "success",
        "steps",
        "invalid",
        "reward",
        "elapsed_s",
    ]
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def write_markdown(rows: List[Dict], out_path: str) -> None:
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    # Simple table grouped by provider/model
    lines = []
    lines.append(f"# Eval Summary: {rows[0]['suite'] if rows else ''}")
    lines.append("")
    lines.append("provider | model | dag | nodes | success | steps | invalid | reward | elapsed_s")
    lines.append(":- | :- | :- | -: | :-: | -: | -: | -: | -:")
    for r in rows:
        lines.append(
            f"{r['provider']} | {r['model']} | {os.path.basename(r['dag'])} | {r['nodes']} | "
            f"{r['success']} | {r['steps']} | {r['invalid']} | {r['reward']} | {r['elapsed_s']:.2f}"
        )
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def main() -> int:
    args = parse_args()
    results = load_results(args.output_root, args.suite)
    if not results:
        print("No results found.")
        return 1

    rows: List[Dict] = []
    for r in results:
        dag = r.get("dag")
        nodes = count_nodes(dag) if dag else 0
        rows.append(
            {
                "suite": args.suite,
                "provider": r.get("provider"),
                "model": r.get("model"),
                "dag": dag,
                "nodes": nodes,
                "success": bool(r.get("success")),
                "steps": len(r.get("steps", [])),
                "invalid": int(r.get("invalid_responses", 0)),
                "reward": int(r.get("total_reward", 0)),
                "elapsed_s": float(r.get("elapsed_seconds", 0.0)),
            }
        )

    out_csv = args.out_csv or os.path.join(args.output_root, "summary", f"{args.suite}.csv")
    out_md = args.out_md or os.path.join("docs", "eval-reports", f"{args.suite}.md")
    write_csv(rows, out_csv)
    write_markdown(rows, out_md)
    print(f"Wrote CSV: {out_csv}")
    print(f"Wrote MD:  {out_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

