#!/usr/bin/env python3
import argparse
import json
import os
from typing import Any, Dict, List, Tuple


def ga_to_nodes_edges(ga: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, int]]]:
    steps = ga.get("steps") or {}
    # Some GA exports have steps as list; convert to dict keyed by id
    if isinstance(steps, list):
        steps = {str(s.get("id")): s for s in steps}

    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, int]] = []

    # Nodes
    for sid, step in steps.items():
        try:
            nid = int(sid)
        except Exception:
            # Some GA use numeric ids already
            nid = int(step.get("id") or 0)
        label = step.get("label") or step.get("name") or step.get("tool_id") or f"step_{nid}"
        nodes.append({
            "id": nid,
            "label": label,
            "tool_id": step.get("tool_id"),
            "type": step.get("type"),
        })

    # Edges via input_connections
    for sid, step in steps.items():
        try:
            tgt = int(sid)
        except Exception:
            tgt = int(step.get("id") or 0)
        conns = step.get("input_connections") or {}
        if isinstance(conns, dict):
            items = conns.items()
        elif isinstance(conns, list):
            items = enumerate(conns)
        else:
            items = []
        for _, c in items:
            if not c:
                continue
            # A connection can be dict or list of dicts
            if isinstance(c, dict):
                src = c.get("id")
                if src is not None:
                    edges.append({"from": int(src), "to": tgt})
            elif isinstance(c, list):
                for cc in c:
                    if not cc:
                        continue
                    src = cc.get("id")
                    if src is not None:
                        edges.append({"from": int(src), "to": tgt})

    # De-duplicate edges
    seen = set()
    deduped = []
    for e in edges:
        key = (e["from"], e["to"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(e)

    return nodes, deduped


def convert_file(in_path: str, out_path: str) -> Dict[str, Any]:
    with open(in_path, "r", encoding="utf-8") as f:
        ga = json.load(f)
    nodes, edges = ga_to_nodes_edges(ga)
    dag = {
        "meta": {"source_path": in_path, "format": "galaxy.ga"},
        "nodes": nodes,
        "edges": edges,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(dag, f, indent=2)
    return {"nodes": len(nodes), "edges": len(edges), "out": out_path}


def main():
    ap = argparse.ArgumentParser(description="Convert Galaxy .ga to canonical DAG JSON")
    ap.add_argument("input", help="Path to .ga file")
    ap.add_argument("-o", "--output", help="Output JSON path (defaults to dags/galaxy/<basename>.json)")
    args = ap.parse_args()

    in_path = args.input
    if not args.output:
        base = os.path.splitext(os.path.basename(in_path))[0]
        out_path = os.path.join("dags", "galaxy", f"{base}.json")
    else:
        out_path = args.output
    stats = convert_file(in_path, out_path)
    print(json.dumps(stats))


if __name__ == "__main__":
    main()

