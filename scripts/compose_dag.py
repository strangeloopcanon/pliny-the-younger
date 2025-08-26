#!/usr/bin/env python3
"""
Compose realistic synthetic DAGs from the node vocabulary (or by scanning DAGs).

Examples:
- python scripts/compose_dag.py --recipe rna-seq --out dags/synthetic/rna_seq_lin.json
- python scripts/compose_dag.py --stages qc,trim,align,variant,report --out dags/synthetic/variant_pipeline.json

Notes:
- If catalog/node_vocab.json exists, it is used to pick realistic nodes.
- Otherwise, this script scans dags/galaxy/*.json on the fly.
"""
import argparse
import glob
import json
import os
import random
import re
from typing import Any, Dict, List, Optional, Tuple


STAGE_KEYWORDS: Dict[str, List[str]] = {
    "qc": ["fastqc", "qualimap", "multiqc", "qc", "report"],
    "trim": ["trim", "cutadapt", "trimgalore", "fastp"],
    "align": ["bwa", "bowtie", "hisat", "star", "align"],
    "sort-index": ["samtools", "sort", "index"],
    "variant": ["gatk", "bcftools", "freebayes", "vcf", "variant"],
    "rna-quant": ["rsem", "kallisto", "salmon", "quant"],
    "chip-peaks": ["macs", "peak", "chip"],
    "assembly": ["hifiasm", "spades", "flye", "assembly"],
    "metagenomics": ["kraken", "metaphlan", "metagen"],
    "bed-ops": ["bedtools", "bedgraph", "bed"],
    "report": ["multiqc", "report", "summary"],
}


RECIPES: Dict[str, List[str]] = {
    "rna-seq": ["qc", "trim", "align", "rna-quant", "report"],
    "chip-seq": ["qc", "align", "chip-peaks", "report"],
    "variant-calling": ["qc", "trim", "align", "sort-index", "variant", "report"],
    "genome-assembly": ["qc", "assembly", "report"],
    "metagenomics": ["qc", "metagenomics", "report"],
    "alignment-only": ["qc", "trim", "align", "report"],
}


def load_vocab() -> List[Dict[str, Any]]:
    # Prefer prebuilt catalog
    vocab_path = os.path.join("catalog", "node_vocab.json")
    nodes: List[Dict[str, Any]] = []
    if os.path.exists(vocab_path):
        try:
            data = json.load(open(vocab_path, "r", encoding="utf-8"))
            for rec in data.get("nodes", []):
                key = rec.get("key") or ""
                labels = rec.get("labels_sample", [])
                nodes.append({"key": key, "labels": labels, "tool_ids": rec.get("tool_ids", [])})
            return nodes
        except Exception:
            pass
    # Fallback: scan DAGs
    for path in glob.glob(os.path.join("dags", "galaxy", "*.json")):
        try:
            j = json.load(open(path, "r", encoding="utf-8"))
        except Exception:
            continue
        for nd in j.get("nodes", []):
            lab = str(nd.get("label") or "")
            tid = str(nd.get("tool_id") or "").strip()
            key = f"tool:{tid}" if tid else f"label:{lab.strip().lower()}"
            nodes.append({"key": key, "labels": [lab], "tool_ids": [tid] if tid else []})
    return nodes


def pick_node_for_stage(stage: str, vocab: List[Dict[str, Any]]) -> Dict[str, Any]:
    kws = STAGE_KEYWORDS.get(stage, [])
    cand: List[Tuple[int, Dict[str, Any]]] = []
    for rec in vocab:
        key = rec.get("key", "")
        labels = " ".join(rec.get("labels", [])).lower()
        key_low = key.lower()
        score = sum(1 for k in kws if k in labels or k in key_low)
        if score > 0:
            cand.append((score, rec))
    if not cand:
        # fallback: anything
        return random.choice(vocab)
    cand.sort(key=lambda x: x[0], reverse=True)
    # sample among top-k to add variety
    topk = max(5, len(cand) // 10)
    return random.choice([r for _, r in cand[:topk]])


def synthesize_dag(stages: List[str], seed: Optional[int] = None) -> Dict[str, Any]:
    if seed is not None:
        random.seed(seed)
    vocab = load_vocab()
    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, int]] = []
    nid = 1
    for stg in stages:
        rec = pick_node_for_stage(stg, vocab)
        label = (rec.get("labels") or ["step"])[0]
        tool_ids = rec.get("tool_ids") or []
        node = {
            "id": nid,
            "label": label,
            "tool_id": tool_ids[0] if tool_ids else None,
            "type": "tool",
        }
        nodes.append(node)
        if nid > 1:
            edges.append({"from": nid - 1, "to": nid})
        nid += 1
    # normalize: ensure None tool_id omitted
    for n in nodes:
        if n.get("tool_id") in (None, ""):
            n.pop("tool_id", None)
    return {
        "meta": {
            "source": "synthetic",
            "stages": stages,
        },
        "nodes": nodes,
        "edges": edges,
    }


def main():
    ap = argparse.ArgumentParser(description="Compose a synthetic DAG from node vocabulary")
    ap.add_argument("--recipe", choices=sorted(RECIPES.keys()))
    ap.add_argument("--stages", type=str, help="Comma-separated stage names (overrides --recipe)")
    ap.add_argument("--out", type=str, required=True, help="Output JSON path (e.g., dags/synthetic/my_dag.json)")
    ap.add_argument("--seed", type=int, default=None)
    args = ap.parse_args()

    if args.stages:
        stages = [s.strip() for s in args.stages.split(",") if s.strip()]
    else:
        stages = RECIPES[args.recipe]

    dag = synthesize_dag(stages, seed=args.seed)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(dag, f, indent=2)
    print(f"Wrote: {args.out}  (nodes={len(dag['nodes'])}, edges={len(dag['edges'])})")


if __name__ == "__main__":
    main()

