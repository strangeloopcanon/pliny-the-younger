#!/usr/bin/env python3
"""
Build DAGs for nf-core pipelines harvested into harvest/nfcore/<repo>@<sha>.

Runs: nextflow run <main.nf> -stub-run -with-dag dag.dot [-profile test]
Parses DOT to canonical DAG JSON in dags/nextflow_nfcore/<repo>@<sha>.json
"""
import json
import os
import subprocess
import sys
from typing import Any, Dict, List

# Import parser
ROOT = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(ROOT, os.pardir))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from parsers.nextflow_dot_to_dag import convert_dot


IN_ROOT = os.path.join("harvest", "nfcore")
OUT_ROOT = os.path.join("dags", "nextflow_nfcore")
MANIFEST = os.path.join(OUT_ROOT, "manifest.json")


def save_manifest(m: Dict[str, Any]):
    os.makedirs(OUT_ROOT, exist_ok=True)
    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(m, f, indent=2)


def main():
    # Load nfcore harvest manifest if present for hints
    harvest_manifest_path = os.path.join(IN_ROOT, "manifest.json")
    harvested = {"items": []}
    if os.path.exists(harvest_manifest_path):
        try:
            harvested = json.load(open(harvest_manifest_path, "r", encoding="utf-8"))
        except Exception:
            pass
    items: List[Dict[str, Any]] = []
    converted = 0
    # Iterate subdirs
    for entry in os.listdir(IN_ROOT):
        proj = os.path.join(IN_ROOT, entry)
        if not os.path.isdir(proj):
            continue
        # find main.nf
        main_rel = None
        # Use harvest hint if available
        for it in harvested.get("items", []):
            if os.path.basename(it.get("out_dir", "")) == entry and it.get("main_rel"):
                main_rel = it["main_rel"]
                break
        if not main_rel:
            # scan
            for root, _, files in os.walk(proj):
                for f in files:
                    if f == "main.nf":
                        main_rel = os.path.relpath(os.path.join(root, f), proj)
                        break
                if main_rel:
                    break
        if not main_rel:
            items.append({"project": proj, "error": "main.nf not found", "status": "error"})
            continue
        try:
            dot_path = os.path.join(proj, "dag.dot")
            cmd = ["nextflow", "run", main_rel, "-stub-run", "-with-dag", dot_path, "-profile", "test"]
            subprocess.run(cmd, cwd=proj, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            out_json = os.path.join(OUT_ROOT, f"{entry}.json")
            stats = convert_dot(dot_path, out_json)
            items.append({"project": proj, "main": main_rel, "dot": dot_path, "out": out_json,
                          "nodes": stats["nodes"], "edges": stats["edges"], "status": "ok"})
            converted += 1
        except Exception as e:
            items.append({"project": proj, "main": main_rel, "error": str(e), "status": "error"})

    manifest = {"summary": {"converted": converted, "projects": len(items)}, "items": items}
    save_manifest(manifest)
    print(json.dumps(manifest["summary"], indent=2))


if __name__ == "__main__":
    main()

