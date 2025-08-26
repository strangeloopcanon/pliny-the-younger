import json
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional


class EnvClient:
    """Tiny client for scripts/mcp_server.py JSON-per-line protocol.

    Usage:
      c = EnvClient()
      c.start()
      c.new_session()
      c.load('dags/galaxy/wfhub_10__v1.json')
      prompt = c.get_prompt()
      runnables = c.list_runnable()
      c.run_step(runnables[0])
      state = c.state()
      c.stop()
    """

    def __init__(self, server: str = "scripts/mcp_server.py"):
        self.server = server
        self.proc: Optional[subprocess.Popen] = None

    def start(self):
        if self.proc is not None:
            return
        self.proc = subprocess.Popen(
            ["python", self.server],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )

    def stop(self):
        if self.proc is not None:
            try:
                self.proc.terminate()
            except Exception:
                pass
            self.proc = None

    def _call(self, method: str, params: Optional[Dict[str, Any]] = None) -> Any:
        assert self.proc and self.proc.stdin and self.proc.stdout, "server not started"
        req: Dict[str, Any] = {"method": method}
        if params:
            req["params"] = params
        self.proc.stdin.write(json.dumps(req) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("server closed pipe")
        resp = json.loads(line)
        if "error" in resp:
            raise RuntimeError(resp["error"])
        return resp.get("result")

    # Convenience wrappers
    def new_session(self) -> Dict[str, Any]:
        return self._call("new_session")

    def use_session(self, session_id: str) -> Dict[str, Any]:
        return self._call("use_session", {"session_id": session_id})

    def list_sessions(self) -> Dict[str, Any]:
        return self._call("list_sessions")

    def load(self, dag_path: str) -> Dict[str, Any]:
        return self._call("load", {"dag": dag_path})

    def get_prompt(self) -> str:
        return self._call("get_prompt")

    def list_runnable(self):
        return self._call("list_runnable")

    def run_step(self, node_id: int, fail_rate: float = 0.0):
        params: Dict[str, Any] = {"id": node_id}
        if fail_rate:
            params["fail_rate"] = fail_rate
        return self._call("run_step", params)

    def plan(self, ids: List[int]):
        return self._call("plan", {"ids": ids})

    def state(self):
        return self._call("state")

    def reset(self):
        return self._call("reset")

    def list_files(self):
        return self._call("list_files")

    def history(self):
        return self._call("history")

    def list_nodes(self):
        return self._call("list_nodes")

    def describe_node(self, node_id: int):
        return self._call("describe_node", {"id": node_id})

    def save_trace(self, path: str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        return self._call("save_trace", {"path": path})
