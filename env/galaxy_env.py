import json
import os
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from .simulators import simulate_node


class GalaxyDAGEnv:
    """Lightweight environment over a DAG JSON (from dags/galaxy).

    - Enforces dependency constraints (edges: from -> to).
    - Simulates step execution by creating dummy output files per node.
    - Exposes simple methods for tooling/agents.
    """

    def __init__(self, dag_path: str, runs_root: str = "runs"):
        self.dag_path = dag_path
        self.dag = json.load(open(dag_path, "r", encoding="utf-8"))
        self.nodes: Dict[int, Dict] = {int(n["id"]): n for n in self.dag["nodes"]}
        self.edges: List[Tuple[int, int]] = [(int(e["from"]), int(e["to"])) for e in self.dag["edges"]]
        self.succ: Dict[int, List[int]] = {i: [] for i in self.nodes}
        self.pred: Dict[int, List[int]] = {i: [] for i in self.nodes}
        for u, v in self.edges:
            if u in self.nodes and v in self.nodes:
                self.succ[u].append(v)
                self.pred[v].append(u)
        # run workspace
        base = os.path.splitext(os.path.basename(dag_path))[0]
        ts = time.strftime("%Y%m%d_%H%M%S")
        self.run_dir = os.path.join(runs_root, base, ts)
        os.makedirs(self.run_dir, exist_ok=True)
        # state
        self.done: Set[int] = set()
        self.created: Dict[int, List[str]] = {}
        self.history: List[int] = []
        self._runs_root = runs_root

    def reset(self) -> Dict:
        self.done.clear()
        self.created.clear()
        self.history.clear()
        # seed initial inputs directory
        inputs = os.path.join(self.run_dir, "inputs")
        os.makedirs(inputs, exist_ok=True)
        with open(os.path.join(inputs, "README.txt"), "w", encoding="utf-8") as f:
            f.write("Seed inputs for initial steps. Replace as needed.\n")
        return self.state()

    def runnable(self) -> List[int]:
        r = []
        for nid in self.nodes:
            if nid in self.done:
                continue
            preds = self.pred.get(nid, [])
            if all(p in self.done for p in preds):
                r.append(nid)
        r.sort()
        return r

    def step(self, node_id: int, fail_rate: float = 0.0) -> Dict[str, Any]:
        if node_id not in self.nodes:
            return {"ok": False, "error": f"unknown node {node_id}", "reward": -1}
        if node_id not in self.runnable():
            return {
                "ok": False,
                "error": f"node {node_id} not runnable (dependencies incomplete)",
                "reward": -1,
            }
        node = self.nodes[node_id]
        label = node.get("label") or f"node_{node_id}"
        nroot = os.path.join(self.run_dir, f"n{node_id}")
        outdir = os.path.join(nroot, "outputs")
        indir = os.path.join(nroot, "inputs")
        os.makedirs(indir, exist_ok=True)
        # Link predecessor outputs (if any) into this node's inputs (symlinks are fine)
        for p in self.pred.get(node_id, []):
            for rel in self.created.get(p, []):
                src = os.path.join(self.run_dir, rel)
                bn = os.path.basename(rel)
                dst = os.path.join(indir, f"{p}_{bn}")
                try:
                    if not os.path.exists(dst):
                        os.symlink(os.path.relpath(src, os.path.dirname(dst)), dst)
                except Exception:
                    # Fallback to copy small files
                    try:
                        import shutil
                        shutil.copyfile(src, dst)
                    except Exception:
                        pass
        try:
            created = simulate_node(
                label, node_id, self.run_dir, indir, outdir, fail_rate=fail_rate
            )
        except Exception as e:
            return {"ok": False, "error": str(e), "reward": -1}
        self.created[node_id] = created
        self.done.add(node_id)
        self.history.append(node_id)
        reward = 0 if self.complete() else 1
        return {
            "ok": True,
            "created": created,
            "done": len(self.done),
            "total": len(self.nodes),
            "reward": reward,
        }

    def complete(self) -> bool:
        return len(self.done) == len(self.nodes)

    def state(self) -> Dict:
        return {
            "run_dir": self.run_dir,
            "done_ids": sorted(self.done),
            "runnable_ids": self.runnable(),
            "total_nodes": len(self.nodes),
            "history": list(self.history),
        }

    def list_files(self) -> List[str]:
        paths: List[str] = []
        for rels in self.created.values():
            paths.extend(rels)
        return sorted(paths)

    def list_nodes(self) -> List[Dict]:
        out = []
        for nid, meta in sorted(self.nodes.items()):
            out.append({
                "id": nid,
                "label": meta.get("label"),
                "tool_id": meta.get("tool_id"),
                "type": meta.get("type"),
                "pred": sorted(self.pred.get(nid, [])),
                "succ": sorted(self.succ.get(nid, [])),
            })
        return out

    def describe_node(self, nid: int) -> Dict:
        if nid not in self.nodes:
            return {"error": f"unknown node {nid}"}
        meta = self.nodes[nid]
        return {
            "id": nid,
            "label": meta.get("label"),
            "tool_id": meta.get("tool_id"),
            "type": meta.get("type"),
            "pred": sorted(self.pred.get(nid, [])),
            "succ": sorted(self.succ.get(nid, [])),
            "done": nid in self.done,
            "runnable": nid in self.runnable(),
        }

    def cleanup(self) -> Dict:
        """Delete this environment's run directory and clear state."""
        try:
            import shutil
            if os.path.isdir(self.run_dir):
                shutil.rmtree(self.run_dir)
            self.done.clear()
            self.created.clear()
            self.history.clear()
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def prompt(self, max_nodes: int = 50) -> str:
        title = os.path.basename(self.dag_path)
        lines = []
        lines.append(f"Workflow: {title}")
        lines.append(f"Nodes: {len(self.nodes)}  Edges: {len(self.edges)}")
        lines.append("Objective: Execute this workflow to completion, producing all outputs.")
        lines.append("Rules: You may only execute runnable steps (no unmet predecessors).")
        lines.append("Action: choose a step from the runnable list; the environment will produce outputs.")
        lines.append("")
        lines.append("Steps (id: label; preds -> this):")
        shown = 0
        for nid in sorted(self.nodes):
            preds = ",".join(str(p) for p in sorted(self.pred.get(nid, []))) or "-"
            lines.append(f"  {nid}: {self.nodes[nid].get('label') or 'step'}; {preds} -> {nid}")
            shown += 1
            if shown >= max_nodes:
                lines.append(f"  ... ({len(self.nodes)-shown} more)")
                break
        lines.append("")
        lines.append("When you start, call list_runnable to see allowed steps, then call run_step <id>.")
        return "\n".join(lines)
