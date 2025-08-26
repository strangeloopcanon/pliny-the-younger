#!/usr/bin/env python3
"""
Sample DAGs by size and keyword/category filters for benchmarking or demos.

Examples:
- python scripts/sample_dags.py --min-nodes 15 --max-nodes 40 --keywords align,trim --limit 5 --format json
- python scripts/sample_dags.py --categories Alignment,Variant calling --limit 10 --output catalog/sample_manifest.json

If `catalog/galaxy_catalog.json` exists it is used for speed; otherwise DAGs are scanned directly.
"""
import argparse
import glob
import json
import os
from typing import Any, Dict, List, Optional


def cat_for_label(label: str) -> str:
    l = (label or "").lower()
    if any(k in l for k in ["rna", "transcript", "rsem", "salmon", "kallisto"]):
        return "RNA-seq"
    if any(k in l for k in ["chip", "macs", "peak"]):
        return "ChIP-seq"
    if any(k in l for k in ["variant", "vcf", "gatk", "freebayes", "bcftools"]):
        return "Variant calling"
    if any(k in l for k in ["metagen", "kraken", "metaphlan"]):
        return "Metagenomics"
    if any(k in l for k in ["assembly", "hifiasm", "spades", "flye"]):
        return "Genome assembly"
    if any(k in l for k in ["fastqc", "qc", "qualimap", "multiqc"]):
        return "QC/reporting"
    if any(k in l for k in ["align", "bwa", "bowtie", "hisat", "star"]):
        return "Alignment"
    if any(k in l for k in ["bedtools", "bedgraph", "bed"]):
        return "BED ops"
    return "Other"


def load_catalog_items() -> Optional[List[Dict[str, Any]]]:
    path = os.path.join("catalog", "galaxy_catalog.json")
    if not os.path.exists(path):
        return None
    try:
        data = json.load(open(path, "r", encoding="utf-8"))
        return data.get("items", [])
    except Exception:
        return None


def scan_dags() -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for p in glob.glob(os.path.join("dags", "galaxy", "*.json")):
        try:
            j = json.load(open(p, "r", encoding="utf-8"))
        except Exception:
            continue
        labels = [str(n.get("label") or "") for n in j.get("nodes", [])]
        items.append({
            "path": p,
            "nodes": len(j.get("nodes", [])),
            "edges": len(j.get("edges", [])),
            "labels": labels,
        })
    return items


def main():
    ap = argparse.ArgumentParser(description="Sample DAGs by size and keyword/category filters")
    ap.add_argument("--min-nodes", type=int, default=0)
    ap.add_argument("--max-nodes", type=int, default=10**9)
    ap.add_argument("--keywords", type=str, default="", help="Comma-separated substrings to match in labels")
    ap.add_argument(
        "--categories",
        type=str,
        default="",
        help="Comma-separated categories (Alignment,Variant calling,RNA-seq,ChIP-seq,Genome assembly,Metagenomics,QC/reporting,BED ops)",
    )
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--format", choices=["text", "json"], default="text")
    ap.add_argument("--output", type=str, default=None, help="Optional path to write a manifest JSON of selections")
    args = ap.parse_args()

    items = load_catalog_items() or scan_dags()
    kw = [s.strip().lower() for s in args.keywords.split(",") if s.strip()]
    cats = [s.strip() for s in args.categories.split(",") if s.strip()]

    def matches(it: Dict[str, Any]) -> bool:
        n = it.get("nodes", 0)
        if not (args.min_nodes <= n <= args.max_nodes):
            return False
        labels = it.get("labels") or it.get("labels_sample") or []
        lab_text = " ".join(labels).lower()
        if kw and not any(k in lab_text for k in kw):
            return False
        if cats:
            dag_cats = {cat_for_label(x) for x in labels}
            if not any(c in dag_cats for c in cats):
                return False
        return True

    # Ensure each item has labels (if coming from catalog sample)
    for it in items:
        if "labels" not in it:
            it["labels"] = it.get("labels_sample", [])

    picks = [it for it in items if matches(it)]
    picks.sort(key=lambda x: x.get("nodes", 0), reverse=True)
    picks = picks[: args.limit]

    if args.format == "json":
        print(json.dumps({"count": len(picks), "items": picks}, indent=2))
    else:
        for it in picks:
            print(f"{it['path']}\tnodes={it['nodes']}\tedges={it.get('edges', 0)}")

    if args.output:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump({"count": len(picks), "items": picks}, f, indent=2)


if __name__ == "__main__":
    main()

