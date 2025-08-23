#!/usr/bin/env python3
import argparse
import json
import os
from typing import Any, Dict, List, Tuple

import pydot


def dot_to_nodes_edges(dot_path: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    graphs = pydot.graph_from_dot_file(dot_path)
    if not graphs:
        return [], []
    g = graphs[0]

    # Heuristic: treat nodes with shape=box as processes; filter out channels/labels
    nodes = []
    idmap = {}
    idx = 0
    for n in g.get_nodes():
        name = n.get_name().strip('"')
        if name in ('node', 'graph', 'edge'):  # DOT defaults
            continue
        shape = (n.get_shape() or '').lower()
        label = (n.get_label() or name).strip('"')
        is_process = (shape == 'box') or ('process' in label.lower())
        if not is_process:
            continue
        idmap[name] = idx
        nodes.append({"id": idx, "label": label, "shape": shape})
        idx += 1

    edges = []
    for e in g.get_edges():
        src = e.get_source().strip('"')
        dst = e.get_destination().strip('"')
        if src in idmap and dst in idmap:
            edges.append({"from": idmap[src], "to": idmap[dst]})

    return nodes, edges


def convert_dot(dot_path: str, out_path: str) -> Dict[str, Any]:
    nodes, edges = dot_to_nodes_edges(dot_path)
    dag = {"meta": {"source_path": dot_path, "format": "nextflow.dot"}, "nodes": nodes, "edges": edges}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(dag, f, indent=2)
    return {"nodes": len(nodes), "edges": len(edges), "out": out_path}


def main():
    ap = argparse.ArgumentParser(description="Convert Nextflow -with-dag DOT to DAG JSON")
    ap.add_argument("dot", help="Path to DOT file")
    ap.add_argument("-o", "--output", help="Output JSON path")
    args = ap.parse_args()

    out = args.output or os.path.splitext(args.dot)[0] + ".json"
    stats = convert_dot(args.dot, out)
    print(json.dumps(stats))


if __name__ == "__main__":
    main()

