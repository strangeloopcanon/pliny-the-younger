#!/usr/bin/env python3
"""
Scan DAGs and build a catalog with per-DAG stats and a node vocabulary.

Outputs:
- catalog/galaxy_catalog.json  # per-DAG nodes/edges and label samples
- catalog/node_vocab.json      # vocabulary of nodes (tool_ids/labels) with frequencies and categories
- catalog/summary.json         # high-level summary (counts, size buckets, categories)
- docs/catalog.md              # human-readable summary
"""
import glob
import json
import os
from collections import Counter, defaultdict
from typing import Any, Dict, List, Tuple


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


def main():
    items: List[Dict[str, Any]] = []
    node_vocab: Dict[str, Dict[str, Any]] = {}
    size_buckets = Counter()
    cat_counts = Counter()
    keyword_counts = Counter()

    paths = glob.glob(os.path.join("dags", "galaxy", "*.json"))
    for path in paths:
        try:
            j = json.load(open(path, "r", encoding="utf-8"))
        except Exception:
            items.append({"path": path, "error": True})
            continue
        nodes = j.get("nodes", [])
        edges = j.get("edges", [])
        labels = [n.get("label") for n in nodes if n.get("label")]
        n_nodes = len(nodes)
        # size buckets
        if n_nodes < 5:
            size_buckets["tiny(<5)"] += 1
        elif n_nodes < 15:
            size_buckets["small(5-14)"] += 1
        elif n_nodes < 40:
            size_buckets["medium(15-39)"] += 1
        elif n_nodes < 100:
            size_buckets["large(40-99)"] += 1
        else:
            size_buckets["xl(100+)"] += 1
        # per-dag
        items.append({
            "path": path,
            "nodes": n_nodes,
            "edges": len(edges),
            "labels_sample": labels[:8],
        })
        # categories and keywords
        dag_cat_counts = Counter()
        for nd in nodes:
            lab = str(nd.get("label") or "")
            dag_cat_counts[cat_for_label(lab)] += 1
            for k in [
                "fastqc","trim","bwa","bowtie","hisat","star","samtools","macs","gatk","vcf",
                "freebayes","bcftools","bedtools","rsem","salmon","kallisto","hifiasm","spades",
                "flye","kraken","metaphlan","qualimap","multiqc"
            ]:
                if k in lab.lower():
                    keyword_counts[k] += 1
            # build node vocab key: prefer tool_id else normalized label
            tid = str(nd.get("tool_id") or "").strip()
            key = f"tool:{tid}" if tid else f"label:{(lab or '').strip().lower()}"
            rec = node_vocab.setdefault(key, {
                "count": 0,
                "tool_ids": set(),
                "labels": set(),
                "types": set(),
                "categories": Counter(),
                "example_dags": set(),
            })
            rec["count"] += 1
            if tid:
                rec["tool_ids"].add(tid)
            if lab:
                rec["labels"].add(lab)
            typ = nd.get("type")
            if typ:
                rec["types"].add(typ)
            rec["categories"][cat_for_label(lab)] += 1
            rec["example_dags"].add(os.path.basename(path))
        # dominant category for dag
        if dag_cat_counts:
            cat_counts[dag_cat_counts.most_common(1)[0][0]] += 1

    items.sort(key=lambda x: x.get("nodes", 0), reverse=True)

    # finalize vocab serialization (convert sets/Counters)
    vocab_list: List[Dict[str, Any]] = []
    for key, rec in node_vocab.items():
        vocab_list.append({
            "key": key,
            "count": rec["count"],
            "tool_ids": sorted(rec["tool_ids"]),
            "labels_sample": sorted(list(rec["labels"]))[:5],
            "types": sorted(rec["types"]),
            "categories": dict(rec["categories"]),
            "example_dags": sorted(list(rec["example_dags"]))[:5],
        })
    vocab_list.sort(key=lambda x: x["count"], reverse=True)

    summary = {
        "total_dags": len(items),
        "size_buckets": dict(size_buckets),
        "category_counts": dict(cat_counts),
        "top_keywords": keyword_counts.most_common(20),
        "top_nodes": [(v["key"], v["count"]) for v in vocab_list[:20]],
    }

    os.makedirs("catalog", exist_ok=True)
    with open(os.path.join("catalog", "galaxy_catalog.json"), "w", encoding="utf-8") as f:
        json.dump({"count": len(items), "items": items}, f, indent=2)
    with open(os.path.join("catalog", "node_vocab.json"), "w", encoding="utf-8") as f:
        json.dump({"count": len(vocab_list), "nodes": vocab_list}, f, indent=2)
    with open(os.path.join("catalog", "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    # docs summary (one sentence per line)
    os.makedirs("docs", exist_ok=True)
    md = []
    md.append("# DAG Catalog Summary")
    md.append("")
    md.append(f"Total DAGs: {summary['total_dags']}.")
    md.append(f"Size buckets: {summary['size_buckets']}.")
    md.append(f"Category counts: {summary['category_counts']}.")
    md.append("Top keywords and node types are summarized below.")
    md.append("")
    md.append("## Top Node Types")
    for k, c in summary["top_nodes"]:
        md.append(f"- {k}: {c} occurrences.")
    md.append("")
    md.append("## Top Tool Keywords")
    for k, c in summary["top_keywords"]:
        md.append(f"- {k}: {c}.")
    with open(os.path.join("docs", "catalog.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    print(json.dumps({
        "total_dags": summary["total_dags"],
        "top_node": summary["top_nodes"][0] if summary["top_nodes"] else None,
    }))


if __name__ == "__main__":
    main()
