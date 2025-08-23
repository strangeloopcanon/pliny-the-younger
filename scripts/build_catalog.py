#!/usr/bin/env python3
"""
Scan DAGs and build a simple catalog with node/edge counts and labels.
Writes: catalog/galaxy_catalog.json
"""
import glob
import json
import os
from typing import Any, Dict, List


def main():
    items: List[Dict[str, Any]] = []
    for path in glob.glob(os.path.join("dags", "galaxy", "*.json")):
        try:
            j = json.load(open(path, "r", encoding="utf-8"))
            nodes = j.get("nodes", [])
            edges = j.get("edges", [])
            labels = [n.get("label") for n in nodes if n.get("label")]
            items.append({
                "path": path,
                "nodes": len(nodes),
                "edges": len(edges),
                "labels_sample": labels[:8],
            })
        except Exception:
            items.append({"path": path, "error": True})
    items.sort(key=lambda x: x.get("nodes", 0), reverse=True)
    out = {"count": len(items), "items": items}
    os.makedirs("catalog", exist_ok=True)
    with open(os.path.join("catalog", "galaxy_catalog.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(json.dumps({"count": len(items), "top_nodes": items[0].get("nodes") if items else 0}))


if __name__ == "__main__":
    main()

