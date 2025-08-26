#!/usr/bin/env python3
"""
Compose realistic synthetic DAGs from the node vocabulary (or by scanning DAGs).

Examples:
- Linear: python scripts/compose_dag.py --recipe rna-seq --out dags/synthetic/rna_seq_lin.json
- Custom stages: python scripts/compose_dag.py --stages qc,trim,align,variant,report --out dags/synthetic/variant_pipeline.json
- Branchy: python scripts/compose_dag.py --recipe variant-calling --branchy --num-branches 2 --out dags/synthetic/variant_branchy.json
- Profiled from real DAG: python scripts/compose_dag.py --profile-dag dags/galaxy/wfhub_612__v12.json --out dags/synthetic/profiled.json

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


def pick_merge_node(vocab: List[Dict[str, Any]]) -> Dict[str, Any]:
    merge_kws = ["multiqc", "merge", "join", "concatenate", "combine", "column"]
    cand: List[Dict[str, Any]] = []
    for rec in vocab:
        text = (rec.get("key", "") + " " + " ".join(rec.get("labels", []))).lower()
        if any(k in text for k in merge_kws):
            cand.append(rec)
    if cand:
        return random.choice(cand)
    # Fallback to a generic label
    return {"key": "label:merge", "labels": ["Merge results"], "tool_ids": []}


def synthesize_linear(stages: List[str], vocab: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, int]]]:
    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, int]] = []
    nid = 1
    for stg in stages:
        rec = pick_node_for_stage(stg, vocab)
        label = (rec.get("labels") or ["step"])[0]
        tool_ids = rec.get("tool_ids") or []
        node = {"id": nid, "label": label, "tool_id": tool_ids[0] if tool_ids else None, "type": "tool"}
        nodes.append(node)
        if nid > 1:
            edges.append({"from": nid - 1, "to": nid})
        nid += 1
    return nodes, edges


def synthesize_branchy(
    pre_stages: List[str],
    branch_stages: List[str],
    post_stages: List[str],
    num_branches: int,
    vocab: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, int]]]:
    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, int]] = []
    nid = 1
    # pre trunk
    for stg in pre_stages:
        rec = pick_node_for_stage(stg, vocab)
        label = (rec.get("labels") or ["step"])[0]
        tool_ids = rec.get("tool_ids") or []
        nodes.append({"id": nid, "label": label, "tool_id": tool_ids[0] if tool_ids else None, "type": "tool"})
        if nid > 1:
            edges.append({"from": nid - 1, "to": nid})
        nid += 1
    trunk_last = nid - 1 if nodes else 0
    # branches
    branch_ends: List[int] = []
    for b in range(num_branches):
        prev = trunk_last
        for stg in branch_stages:
            rec = pick_node_for_stage(stg, vocab)
            label = (rec.get("labels") or ["step"])[0]
            tool_ids = rec.get("tool_ids") or []
            nodes.append({"id": nid, "label": label, "tool_id": tool_ids[0] if tool_ids else None, "type": "tool"})
            if prev:
                edges.append({"from": prev, "to": nid})
            prev = nid
            nid += 1
        branch_ends.append(prev)
    # merge
    mrec = pick_merge_node(vocab)
    mlabel = (mrec.get("labels") or ["Merge results"])[0]
    mtool_ids = mrec.get("tool_ids") or []
    nodes.append({"id": nid, "label": mlabel, "tool_id": mtool_ids[0] if mtool_ids else None, "type": "tool"})
    merge_id = nid
    for end in branch_ends:
        edges.append({"from": end, "to": merge_id})
    nid += 1
    # post trunk
    prev = merge_id
    for stg in post_stages:
        rec = pick_node_for_stage(stg, vocab)
        label = (rec.get("labels") or ["step"])[0]
        tool_ids = rec.get("tool_ids") or []
        nodes.append({"id": nid, "label": label, "tool_id": tool_ids[0] if tool_ids else None, "type": "tool"})
        edges.append({"from": prev, "to": nid})
        prev = nid
        nid += 1
    return nodes, edges


def analyze_profile(dag_path: str) -> List[str]:
    # Return stage names mapped from categories in a rough topological order, de-duplicated per consecutive runs
    j = json.load(open(dag_path, "r", encoding="utf-8"))
    nodes = {int(n["id"]): n for n in j.get("nodes", [])}
    edges = [(int(e["from"]), int(e["to"])) for e in j.get("edges", [])]
    succ = {i: [] for i in nodes}
    indeg = {i: 0 for i in nodes}
    for u, v in edges:
        if u in nodes and v in nodes:
            succ[u].append(v)
            indeg[v] += 1

    from collections import deque
    q = deque([i for i, d in indeg.items() if d == 0])
    order: List[int] = []
    while q:
        u = q.popleft()
        order.append(u)
        for v in succ[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)

    def cat_for_label(label: str) -> str:
        l = (label or "").lower()
        if any(k in l for k in ["rna", "transcript", "rsem", "salmon", "kallisto"]):
            return "rna-quant"
        if any(k in l for k in ["chip", "macs", "peak"]):
            return "chip-peaks"
        if any(k in l for k in ["variant", "vcf", "gatk", "freebayes", "bcftools"]):
            return "variant"
        if any(k in l for k in ["metagen", "kraken", "metaphlan"]):
            return "metagenomics"
        if any(k in l for k in ["assembly", "hifiasm", "spades", "flye"]):
            return "assembly"
        if any(k in l for k in ["fastqc", "qc", "qualimap", "multiqc", "report"]):
            return "report"
        if any(k in l for k in ["align", "bwa", "bowtie", "hisat", "star"]):
            return "align"
        if any(k in l for k in ["trim", "cutadapt", "trimgalore", "fastp"]):
            return "trim"
        if any(k in l for k in ["samtools", "sort", "index"]):
            return "sort-index"
        return "other"

    stages = [cat_for_label(nodes[i].get("label")) for i in order]
    # compress consecutive duplicates and drop 'other' unless necessary
    compressed: List[str] = []
    for s in stages:
        if s == "other":
            continue
        if not compressed or compressed[-1] != s:
            compressed.append(s)
    if not compressed:
        compressed = ["qc", "align", "report"]
    return compressed


def synthesize_dag(
    stages: List[str],
    seed: Optional[int] = None,
    branchy: bool = False,
    num_branches: int = 2,
    branch_stages_override: Optional[List[str]] = None,
) -> Dict[str, Any]:
    if seed is not None:
        random.seed(seed)
    vocab = load_vocab()
    if not branchy:
        nodes, edges = synthesize_linear(stages, vocab)
    else:
        # split into pre / branch / post segments
        if branch_stages_override:
            branch_body = branch_stages_override
            pre = stages[: max(1, len(stages) // 4)]
            post = stages[-max(1, len(stages) // 5):] if len(stages) > 2 else ["report"]
        else:
            pre = stages[: max(1, len(stages) // 4)]
            post = stages[-max(1, len(stages) // 5):] if len(stages) > 2 else ["report"]
            body = stages[len(pre) : max(len(stages) - len(post), len(pre) + 1)]
            branch_body = body or ["align", "variant"]
        nodes, edges = synthesize_branchy(pre, branch_body, post, num_branches, vocab)
    # normalize: ensure None tool_id omitted
    for n in nodes:
        if n.get("tool_id") in (None, ""):
            n.pop("tool_id", None)
    return {
        "meta": {
            "source": "synthetic",
            "stages": stages,
            "branchy": branchy,
            "num_branches": num_branches if branchy else 0,
        },
        "nodes": nodes,
        "edges": edges,
    }


def main():
    ap = argparse.ArgumentParser(description="Compose a synthetic DAG from node vocabulary")
    ap.add_argument("--recipe", choices=sorted(RECIPES.keys()))
    ap.add_argument("--stages", type=str, help="Comma-separated stage names (overrides --recipe)")
    ap.add_argument("--branchy", action="store_true", help="Create a branchy DAG with parallel branches and a merge")
    ap.add_argument("--num-branches", type=int, default=2)
    ap.add_argument("--branch-stages", type=str, default=None, help="Comma-separated stages for each branch (same for all branches)")
    ap.add_argument("--profile-dag", type=str, default=None, help="Path to a real DAG to profile stage sequence from")
    ap.add_argument("--out", type=str, required=True, help="Output JSON path (e.g., dags/synthetic/my_dag.json)")
    ap.add_argument("--seed", type=int, default=None)
    args = ap.parse_args()

    if args.profile_dag:
        stages = analyze_profile(args.profile_dag)
    elif args.stages:
        stages = [s.strip() for s in args.stages.split(",") if s.strip()]
    else:
        stages = RECIPES[args.recipe]

    branch_stages_override = None
    if args.branch_stages:
        branch_stages_override = [s.strip() for s in args.branch_stages.split(",") if s.strip()]

    dag = synthesize_dag(
        stages,
        seed=args.seed,
        branchy=args.branchy,
        num_branches=max(2, args.num_branches) if args.branchy else 0,
        branch_stages_override=branch_stages_override,
    )
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(dag, f, indent=2)
    print(f"Wrote: {args.out}  (nodes={len(dag['nodes'])}, edges={len(dag['edges'])})")


if __name__ == "__main__":
    main()
