#!/usr/bin/env python3
import argparse
import json
import os
import sys
# Ensure repo root on sys.path when run from scripts/
ROOT = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(ROOT, os.pardir))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
from env.galaxy_env import GalaxyDAGEnv


def main():
    ap = argparse.ArgumentParser(description="Play a DAG environment from a JSON file")
    ap.add_argument("dag", help="Path to DAG JSON (from dags/galaxy)")
    ap.add_argument("--runs-root", default="runs", help="Directory to store run artifacts (default: runs)")
    ap.add_argument("--print-prompt", action="store_true", help="Print the task prompt then exit")
    args = ap.parse_args()

    env = GalaxyDAGEnv(args.dag, runs_root=args.runs_root)
    env.reset()
    if args.print_prompt:
        print(env.prompt())
        return

    print(env.prompt())
    while True:
        st = env.state()
        if env.complete():
            print("All steps completed.")
            break
        print(f"Runnable: {st['runnable_ids']}  Done: {len(st['done_ids'])}/{st['total_nodes']}")
        try:
            raw = input("run_step <id> | list | state | quit > ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not raw:
            continue
        if raw in ("q", "quit", "exit"):
            break
        if raw in ("l", "list"):
            print(st["runnable_ids"])
            continue
        if raw in ("s", "state"):
            print(json.dumps(env.state(), indent=2))
            continue
        if raw.startswith("run_step"):
            parts = raw.split()
            if len(parts) != 2 or not parts[1].isdigit():
                print("Usage: run_step <id>")
                continue
            nid = int(parts[1])
            res = env.step(nid)
            if not res.get("ok"):
                print("Error:", res.get("error"))
            else:
                print(f"Created: {res['created']}")
        else:
            print("Unknown command")


if __name__ == "__main__":
    main()
