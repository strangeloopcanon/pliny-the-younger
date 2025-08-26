#!/usr/bin/env python3
"""
Minimal JSON-RPC-like server over stdin/stdout for interacting with the DAG env.

Request (one JSON per line):
  {"method":"load","params":{"dag":"dags/galaxy/wfhub_2__v1.json"}}
  {"method":"get_prompt"}
  {"method":"list_runnable"}
  {"method":"run_step","params":{"id": 3}}
  {"method":"state"}
  {"method":"reset"}

Responses are JSON per line with either {"result": ...} or {"error": ...}.
"""
import json
import os
import sys
# Ensure repo root on sys.path when running from scripts/
ROOT = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(ROOT, os.pardir))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
from env.galaxy_env import GalaxyDAGEnv  # noqa: E402


class Server:
    def __init__(self):
        self.sessions = {}
        self.active = None  # session id

    def _get_env(self, sid=None):
        sid = self.active if sid is None else sid
        if sid is None or sid not in self.sessions:
            return None
        return self.sessions[sid]

    def handle(self, req):
        m = req.get("method")
        p = req.get("params") or {}

        if m == "new_session":
            sid = str(len(self.sessions))
            self.sessions[sid] = None
            self.active = sid
            return {"result": {"session_id": sid}}

        if m == "use_session":
            sid = str(p.get("session_id"))
            if sid not in self.sessions:
                return {"error": "unknown session"}
            self.active = sid
            return {"result": {"session_id": sid}}

        if m == "list_sessions":
            return {
                "result": {
                    "active": self.active,
                    "sessions": list(self.sessions.keys()),
                }
            }

        if m == "load":
            dag = p.get("dag")
            if not dag:
                return {"error": "missing dag"}
            if self.active is None:
                self.active = "0"
                self.sessions[self.active] = None
            runs_root = p.get("runs_root") or "runs"
            env = GalaxyDAGEnv(dag, runs_root=runs_root)
            env.reset()
            self.sessions[self.active] = env
            return {
                "result": {
                    "ok": True,
                    "session_id": self.active,
                    "run_dir": env.run_dir,
                }
            }

        env = self._get_env()
        if env is None:
            return {"error": "no active session; call new_session and load first"}

        if m == "get_prompt":
            return {"result": env.prompt()}
        if m == "list_runnable":
            return {"result": env.runnable()}
        if m == "run_step":
            nid = p.get("id")
            if nid is None:
                return {"error": "missing id"}
            fail_rate = float(p.get("fail_rate", 0.0))
            res = env.step(int(nid), fail_rate=fail_rate)
            reward = res.pop("reward", None)
            if not res.get("ok", False):
                return {"error": res.get("error", "step failed"), "reward": reward}
            return {"result": res, "reward": reward}
        if m == "plan":
            ids = p.get("ids")
            if not isinstance(ids, list):
                return {"error": "missing ids"}
            executed = []
            blocked = None
            for raw_id in ids:
                nid = int(raw_id)
                if nid not in env.runnable():
                    blocked = {"id": nid, "reason": "not runnable"}
                    break
                res = env.step(nid)
                if not res.get("ok"):
                    blocked = {"id": nid, "reason": res.get("error")}
                    break
                executed.append(nid)
            out = {"executed": executed}
            if blocked:
                out["blocked"] = blocked
            return {"result": out}
        if m == "state":
            return {"result": env.state()}
        if m == "reset":
            return {"result": env.reset()}
        if m == "cleanup":
            return {"result": env.cleanup()}
        if m == "list_files":
            return {"result": env.list_files()}
        if m == "history":
            return {"result": env.history}
        if m == "list_nodes":
            return {"result": env.list_nodes()}
        if m == "describe_node":
            nid = p.get("id")
            if nid is None:
                return {"error": "missing id"}
            return {"result": env.describe_node(int(nid))}
        if m == "save_trace":
            path = p.get("path")
            if not path:
                return {"error": "missing path"}
            import os

            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "dag": env.dag_path,
                        "history": env.history,
                        "files": env.list_files(),
                    },
                    f,
                    indent=2,
                )
            return {"result": {"ok": True, "path": path}}
        return {"error": f"unknown method {m}"}


def main():
    srv = Server()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            resp = srv.handle(req)
        except Exception as e:
            resp = {"error": str(e)}
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
