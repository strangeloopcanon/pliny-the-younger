#!/usr/bin/env python3
"""
Build Nextflow DAGs by running `nextflow run ... -stub-run -with-dag` for each harvested project.

Inputs:  harvest/workflowhub/nf/wfhub_*__v*/ (projects)
Outputs: dags/nextflow/wfhub_*__v*.json (via parsing the DOT)
Manifest: dags/nextflow_manifest.json

Requirements:
- Nextflow installed and on PATH (`nextflow -version` works), Java available.
- Python packages: pydot (pip install pydot)
"""
import argparse
import glob
import json
import os
import subprocess
import sys
from typing import Any, Dict, List

# Ensure repo root on path for parsers
ROOT = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(ROOT, os.pardir))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from parsers.nextflow_dot_to_dag import convert_dot


PROJ_ROOT = os.path.join("harvest", "workflowhub", "nf")
OUT_DIR = os.path.join("dags", "nextflow")
MANIFEST = os.path.join("dags", "nextflow_manifest.json")
NF_MANIFEST = os.path.join("harvest", "workflowhub", "nf_manifest.json")


def load_manifest(path: str) -> Dict[str, Any]:
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"items": []}
    return {"items": []}


def save_manifest(m: Dict[str, Any]):
    os.makedirs(os.path.dirname(MANIFEST), exist_ok=True)
    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(m, f, indent=2)


def find_main(proj_dir: str, hint: str = None) -> str:
    if hint and os.path.exists(os.path.join(proj_dir, hint)):
        return hint
    # Prefer main.nf at root, else first .nf found
    candidate = os.path.join(proj_dir, "main.nf")
    if os.path.exists(candidate):
        return "main.nf"
    for root, _, files in os.walk(proj_dir):
        for f in files:
            if f.endswith(".nf"):
                rel = os.path.relpath(os.path.join(root, f), proj_dir)
                return rel
    raise FileNotFoundError("No .nf found in project")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nf-args", dest="nf_args", type=str, default="", help="Extra args to pass to nextflow run (e.g., '-profile test')")
    args = ap.parse_args()

    nf_manifest = load_manifest(NF_MANIFEST)
    # Only consider projects that were actually saved (skip empty dirs made during probing)
    saved_bases = set()
    hints: Dict[str, str] = {}
    for it in nf_manifest.get("items", []):
        base = os.path.basename(it.get("project_dir", ""))
        if it.get("status") == "saved" and base:
            saved_bases.add(base)
            if it.get("main_rel"):
                hints[base] = it["main_rel"]

    items: List[Dict[str, Any]] = []
    converted = 0
    # Enumerate only saved project directories
    all_projects = sorted(glob.glob(os.path.join(PROJ_ROOT, 'wfhub_*__v*')))
    projects = [p for p in all_projects if os.path.basename(p) in saved_bases]

    for proj in projects:
        base = os.path.basename(proj)
        hint = hints.get(base)
        try:
            main_rel = find_main(proj, hint)
            dot_path = os.path.join(proj, "dag.dot")
            base_cmd = ["nextflow", "run", main_rel, "-stub-run", "-with-dag", dot_path]
            attempts = []
            # Prefer static graph when available (fewer env dependencies)
            base_graph = ["nextflow", "graph", main_rel, "-o", dot_path]
            attempts.append(base_graph + (args.nf_args.split() if args.nf_args else []))
            attempts.append(base_graph + ["-profile", "test"] + (args.nf_args.split() if args.nf_args else []))
            attempts.append(base_graph + ["-dsl2"] + (args.nf_args.split() if args.nf_args else []))
            # Fallback to run + stub-run
            attempts.append(base_cmd + (args.nf_args.split() if args.nf_args else []))
            attempts.append(base_cmd + ["-profile", "test"] + (args.nf_args.split() if args.nf_args else []))
            attempts.append(base_cmd + ["-dsl2"] + (args.nf_args.split() if args.nf_args else []))

            last_err = None
            ran_ok = False
            for cmd in attempts:
                try:
                    res = subprocess.run(cmd, cwd=proj, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    ran_ok = True
                    break
                except subprocess.CalledProcessError as e:
                    last_err = e
                    continue
            if not ran_ok:
                # Record error with some stderr context
                msg = str(last_err)
                if hasattr(last_err, 'stderr') and last_err.stderr:
                    try:
                        tail = last_err.stderr.decode('utf-8', errors='ignore')[-1000:]
                        msg += "\n--- stderr tail ---\n" + tail
                    except Exception:
                        pass
                items.append({"project": proj, "main": main_rel, "error": msg, "status": "error"})
                continue
            out_json = os.path.join(OUT_DIR, f"{base}.json")
            stats = convert_dot(dot_path, out_json)
            items.append({"project": proj, "main": main_rel, "dot": dot_path, "out": out_json,
                          "nodes": stats["nodes"], "edges": stats["edges"], "status": "ok"})
            converted += 1
        except Exception as e:
            items.append({"project": proj, "main": hint, "error": str(e), "status": "error"})

    manifest = {"summary": {"converted": converted, "projects": len(projects)}, "items": items}
    save_manifest(manifest)
    print(json.dumps(manifest["summary"], indent=2))


if __name__ == "__main__":
    main()
