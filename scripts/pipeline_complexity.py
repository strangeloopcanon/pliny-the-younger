#!/usr/bin/env python3
"""Compute complexity metrics and reproducibility fingerprints for Galaxy DAGs."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, deque
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class PipelineMetrics:
    path: Path
    nodes: int
    edges: int
    tool_nodes: int
    data_inputs: int
    param_inputs: int
    collection_inputs: int
    unique_tool_ids: int
    longest_path: int
    max_out_degree: int
    avg_fan_out: float
    pipeline_sha256: str
    toolset_fingerprint: Optional[str]
    complexity_score: float

    def as_row(self) -> Tuple[str, int, int, int, int, int, int, int, int, int, float, str, Optional[str], float]:
        return (
            str(self.path),
            self.nodes,
            self.edges,
            self.tool_nodes,
            self.data_inputs,
            self.param_inputs,
            self.collection_inputs,
            self.unique_tool_ids,
            self.longest_path,
            self.max_out_degree,
            round(self.avg_fan_out, 3),
            self.pipeline_sha256,
            self.toolset_fingerprint,
            round(self.complexity_score, 3),
        )


def load_catalog(catalog_path: Path) -> Sequence[Dict[str, object]]:
    with catalog_path.open() as fh:
        payload = json.load(fh)
    if isinstance(payload, dict) and "items" in payload:
        return payload["items"]
    raise ValueError(f"Unrecognised catalog structure for {catalog_path}")


def load_dag(path: Path) -> Dict[str, object]:
    with path.open() as fh:
        return json.load(fh)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fingerprint_tool_ids(tool_ids: Iterable[str]) -> Optional[str]:
    deduped = sorted(tid for tid in tool_ids if tid)
    if not deduped:
        return None
    joined = "\n".join(deduped)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def compute_longest_path_and_degrees(nodes: Sequence[Dict[str, object]], edges: Sequence[Dict[str, int]]) -> Tuple[int, int, float]:
    adjacency: Dict[int, List[int]] = {}
    indegree: Dict[int, int] = {}
    for node in nodes:
        node_id = int(node["id"])
        adjacency[node_id] = []
        indegree[node_id] = 0
    for edge in edges:
        src = int(edge["from"])
        dst = int(edge["to"])
        adjacency[src].append(dst)
        indegree[dst] += 1
    queue: deque[int] = deque(node_id for node_id, degree in indegree.items() if degree == 0)
    longest: Dict[int, int] = {node_id: 0 for node_id in indegree}
    visited = 0
    while queue:
        node_id = queue.popleft()
        visited += 1
        for dst in adjacency[node_id]:
            longest[dst] = max(longest[dst], longest[node_id] + 1)
            indegree[dst] -= 1
            if indegree[dst] == 0:
                queue.append(dst)
    if visited != len(nodes):
        raise ValueError("Graph contains cycles or disconnected metadata prevents traversal")
    longest_path = max(longest.values(), default=0)
    max_out_degree = max((len(children) for children in adjacency.values()), default=0)
    avg_fan_out = len(edges) / len(nodes) if nodes else 0.0
    return longest_path, max_out_degree, avg_fan_out


def compute_metrics(dag_path: Path) -> PipelineMetrics:
    dag = load_dag(dag_path)
    nodes: Sequence[Dict[str, object]] = dag["nodes"]
    edges: Sequence[Dict[str, int]] = dag["edges"]
    type_counts = Counter(node.get("type") for node in nodes)
    tool_ids = {str(node.get("tool_id")) for node in nodes if node.get("tool_id")}
    longest_path, max_out_degree, avg_fan_out = compute_longest_path_and_degrees(nodes, edges)
    complexity_score = (
        len(nodes)
        + 0.5 * len(edges)
        + 1.5 * type_counts.get("tool", 0)
        + 2.0 * len(tool_ids)
        + longest_path
        + 0.25 * max_out_degree
    )
    return PipelineMetrics(
        path=dag_path,
        nodes=len(nodes),
        edges=len(edges),
        tool_nodes=type_counts.get("tool", 0),
        data_inputs=type_counts.get("data_input", 0),
        param_inputs=type_counts.get("parameter_input", 0),
        collection_inputs=type_counts.get("data_collection_input", 0),
        unique_tool_ids=len(tool_ids),
        longest_path=longest_path,
        max_out_degree=max_out_degree,
        avg_fan_out=avg_fan_out,
        pipeline_sha256=sha256_file(dag_path),
        toolset_fingerprint=fingerprint_tool_ids(tool_ids),
        complexity_score=complexity_score,
    )


def resolve_dag_path(item: Dict[str, object], base_dir: Path) -> Path:
    raw_path = item.get("path")
    if not isinstance(raw_path, str):
        raise ValueError("Catalog entry missing string 'path'")
    dag_path = (base_dir / raw_path).resolve()
    if not dag_path.exists():
        raise FileNotFoundError(f"DAG file not found: {dag_path}")
    return dag_path


def format_row(row: Tuple) -> str:
    return "\t".join("" if value is None else str(value) for value in row)


def main() -> None:
    parser = argparse.ArgumentParser(description="Rank Galaxy pipelines by structural complexity.")
    parser.add_argument("--catalog", type=Path, default=Path("catalog/galaxy_catalog.json"), help="Path to the Galaxy catalog JSON.")
    parser.add_argument("--limit", type=int, default=10, help="Number of rows to print.")
    parser.add_argument("--base-dir", type=Path, default=Path("."), help="Repository root containing DAG paths.")
    args = parser.parse_args()

    items = load_catalog(args.catalog)
    metrics: List[PipelineMetrics] = []
    for item in items:
        dag_path = resolve_dag_path(item, args.base_dir)
        metrics.append(compute_metrics(dag_path))
    metrics.sort(key=lambda m: m.complexity_score, reverse=True)

    header = (
        "path",
        "nodes",
        "edges",
        "tool_nodes",
        "data_inputs",
        "param_inputs",
        "collection_inputs",
        "unique_tool_ids",
        "longest_path",
        "max_out_degree",
        "avg_fan_out",
        "pipeline_sha256",
        "toolset_fingerprint",
        "complexity_score",
    )
    print(format_row(header))
    for metric in metrics[: args.limit]:
        print(format_row(metric.as_row()))


if __name__ == "__main__":
    main()
