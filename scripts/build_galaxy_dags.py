#!/usr/bin/env python3
"""
Batch-convert all harvested WorkflowHub Galaxy .ga files to DAG JSON.

Reads from: harvest/workflowhub/ga/*.ga
Writes to:  dags/galaxy/<basename>.json
Manifest:    dags/galaxy_manifest.json (summary of conversions)
"""
import glob
import json
import os
import sys
from typing import Any, Dict, List

# Ensure repo root on sys.path so we can import parsers/* when running from scripts/*
ROOT = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(ROOT, os.pardir))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from parsers.galaxy_to_dag import convert_file


GA_DIR = os.path.join("harvest", "workflowhub", "ga")
OUT_DIR = os.path.join("dags", "galaxy")
MANIFEST = os.path.join("dags", "galaxy_manifest.json")


def load_manifest() -> Dict[str, Any]:
    if os.path.exists(MANIFEST):
        try:
            with open(MANIFEST, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"items": []}
    return {"items": []}


def save_manifest(m: Dict[str, Any]):
    os.makedirs(os.path.dirname(MANIFEST), exist_ok=True)
    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(m, f, indent=2)


def main():
    items: List[Dict[str, Any]] = []
    total = 0
    for path in glob.glob(os.path.join(GA_DIR, '*.ga')):
        base = os.path.splitext(os.path.basename(path))[0]
        out_path = os.path.join(OUT_DIR, f"{base}.json")
        try:
            stats = convert_file(path, out_path)
            items.append({"path": path, "out": out_path, "nodes": stats["nodes"], "edges": stats["edges"], "status": "ok"})
            total += 1
        except Exception as e:
            items.append({"path": path, "out": out_path, "error": str(e), "status": "error"})

    manifest = {"summary": {"converted": total, "total_inputs": len(items)}, "items": items}
    save_manifest(manifest)
    print(json.dumps(manifest["summary"], indent=2))


if __name__ == "__main__":
    main()
