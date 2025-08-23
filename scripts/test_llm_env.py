#!/usr/bin/env python3
"""
LLM loop test for the DAG environment using OpenAI Responses API (latest-model).

Requirements:
- pip install openai
- OPENAI_API_KEY in environment (or in your shell)

Usage examples:
  python scripts/test_llm_env.py                          # auto-picks a DAG (>=10 nodes)
  python scripts/test_llm_env.py --dag dags/galaxy/wfhub_10__v1.json --max-steps 30
  python scripts/test_llm_env.py --model gpt-5 --min-nodes 20
"""
import argparse
import glob
import json
import os
import sys
import time
from typing import Any, Dict, Optional

from openai import OpenAI

# Ensure repo root on sys.path and import local client
ROOT = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(ROOT, os.pardir))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
from env.client import EnvClient


def pick_dag(path: Optional[str], min_nodes: int) -> str:
    if path:
        return path
    best = None
    for p in glob.glob(os.path.join("dags", "galaxy", "*.json")):
        try:
            j = json.load(open(p, "r", encoding="utf-8"))
            if len(j.get("nodes", [])) >= min_nodes:
                return p
            if best is None:
                best = p
        except Exception:
            continue
    return best or ""


def build_system_prompt() -> str:
    return (
        "You are an assistant executing a scientific workflow represented as a DAG.\n"
        "Constraints:\n"
        "- You may only execute steps whose IDs are listed in 'runnable_ids'.\n"
        "- Each step completes and produces files; no parameters are required.\n"
        "- Goal: complete the workflow by selecting valid runnable IDs in sequence.\n\n"
        "Response format: strictly output a single JSON object with one of:\n"
        "  {\"action\": \"run_step\", \"id\": <integer>}\n"
        "  {\"action\": \"finish\"}\n"
    )


def build_user_prompt(prompt_text: str, state: Dict[str, Any]) -> str:
    return (
        f"TASK PROMPT:\n{prompt_text}\n\n"
        f"STATE:\n"
        f"done_ids={state.get('done_ids')}\n"
        f"runnable_ids={state.get('runnable_ids')}\n"
        f"total_nodes={state.get('total_nodes')}\n"
        f"history={state.get('history')}\n\n"
        "Choose the next action as per the response format."
    )


def ask_model(model: str, system: str, user: str, strict_json: bool = False) -> Dict[str, Any]:
    client = OpenAI()
    responses_kwargs = {
        "model": model,
        "input": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    if strict_json:
        # Prefer structured output if the installed client supports it
        responses_kwargs["response_format"] = {
            "type": "json_schema",
            "json_schema": {
                "name": "dag_action",
                "schema": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["run_step", "finish"]},
                        "id": {"type": "integer"},
                    },
                    "required": ["action"],
                    "additionalProperties": False,
                },
                "strict": True,
            },
        }
    text = None
    try:
        resp = client.responses.create(**responses_kwargs)
        try:
            text = resp.output_text
        except Exception:
            text = str(resp)
    except TypeError as e:
        # Older client version may not support `response_format`. Retry without it.
        if "response_format" in str(e):
            responses_kwargs.pop("response_format", None)
            resp = client.responses.create(**responses_kwargs)
            try:
                text = resp.output_text
            except Exception:
                text = str(resp)
        else:
            # Fallback to Chat Completions for very old clients
            chat = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            )
            text = chat.choices[0].message.content
    # Extract JSON object from the text
    data = None
    try:
        data = json.loads(text)
    except Exception:
        # Try naive bracket extraction
        import re
        m = re.search(r"\{[\s\S]*\}", text)
        if m:
            try:
                data = json.loads(m.group(0))
            except Exception:
                pass
    if not isinstance(data, dict):
        raise ValueError(f"Model returned non-JSON or invalid format: {text[:200]}")
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dag", type=str, default=None, help="Path to DAG JSON (defaults to a >=min-nodes one)")
    ap.add_argument("--min-nodes", type=int, default=10)
    ap.add_argument("--max-steps", type=int, default=30)
    ap.add_argument("--model", type=str, default="gpt-5")
    ap.add_argument("--strict-json", action="store_true", help="Ask the model with a strict JSON schema response_format")
    ap.add_argument("--mock", action="store_true", help="Bypass the model and greedily pick the first runnable step (for local smoke tests)")
    ap.add_argument("--openai-key", type=str, default=None, help="Explicit OpenAI API key (overrides env/.env)")
    args = ap.parse_args()

    dag = pick_dag(args.dag, args.min_nodes)
    if not dag:
        raise SystemExit("No DAG JSON found under dags/galaxy/")
    print(f"Using DAG: {dag}")

    # Ensure OPENAI_API_KEY is available (from CLI arg, environment, or .env file)
    def ensure_openai_key():
        if args.mock:
            return  # not needed in mock mode
        if args.openai_key:
            os.environ["OPENAI_API_KEY"] = args.openai_key
            return
        if os.getenv("OPENAI_API_KEY"):
            return
        # Try to load from repo .env (without requiring python-dotenv)
        env_path = os.path.join(REPO_ROOT, ".env")
        if os.path.exists(env_path):
            try:
                with open(env_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line or line.startswith("#"):
                            continue
                        if line.startswith("OPENAI_API_KEY="):
                            _, val = line.split("=", 1)
                            val = val.strip().strip('"').strip("'")
                            if val:
                                os.environ["OPENAI_API_KEY"] = val
                                return
            except Exception:
                pass
        # If still not set, let OpenAI client raise a helpful error later

    ensure_openai_key()

    # Start env server
    cli = EnvClient()
    cli.start()
    try:
        cli.new_session()
        cli.load(dag)
        system = build_system_prompt()
        prompt_text = cli.get_prompt()

        steps = 0
        while steps < args.max_steps:
            st = cli.state()
            if not st.get("runnable_ids"):
                print("No runnable steps left.")
                break
            user = build_user_prompt(prompt_text, st)
            if args.mock:
                decision = {"action": "run_step", "id": int(st["runnable_ids"][0])}
            else:
                try:
                    decision = ask_model(args.model, system, user, strict_json=args.strict_json)
                except Exception as e:
                    print("Model parse error:", e)
                    # Try again by nudging toward JSON
                    system_json_only = system + "\nAlways output valid JSON only."
                    decision = ask_model(args.model, system_json_only, user, strict_json=args.strict_json)

            action = decision.get("action")
            if action == "finish":
                print("Model requested finish.")
                break
            if action == "run_step":
                nid = decision.get("id")
                if not isinstance(nid, int):
                    print("Invalid id in decision:", decision)
                    continue
                res = cli.run_step(nid)
                if not res.get("ok"):
                    print("Env rejected action:", res)
                    # Provide feedback by appending error to user prompt next round
                else:
                    print(f"Ran step {nid}; created: {res.get('created')[:2]}")
                    steps += 1
            else:
                print("Unknown action from model:", decision)
                # Continue loop, ask again
        # Save trace
        ts = time.strftime("%Y%m%d_%H%M%S")
        out = os.path.join("traces", f"{os.path.splitext(os.path.basename(dag))[0]}__{ts}.json")
        cli.save_trace(out)
        print("Saved trace:", out)
    finally:
        cli.stop()


if __name__ == "__main__":
    main()
