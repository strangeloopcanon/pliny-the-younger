#!/usr/bin/env python3
"""CLI to run the DAG evaluation loop against one or more LLM providers."""
import argparse
import os
import sys
from typing import List

# Ensure repo root on sys.path
ROOT = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(ROOT, os.pardir))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
SRC_ROOT = os.path.join(REPO_ROOT, "src")
if SRC_ROOT not in sys.path:
    sys.path.insert(0, SRC_ROOT)

try:
    from dotenv import load_dotenv  # type: ignore
except Exception:  # pragma: no cover - optional dependency
    load_dotenv = None

from pliny_the_younger.evals import AdapterRegistry, EvaluationConfig, EvaluationRunner
from pliny_the_younger.evals.adapters import AdapterError


def ensure_dotenv(dotenv_path: str = ".env") -> None:
    if load_dotenv and os.path.exists(dotenv_path):
        load_dotenv(dotenv_path)


def parse_args(argv: List[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dag", required=False, help="Path to a DAG JSON file")
    parser.add_argument(
        "--model",
        action="append",
        required=False,
        help="Model spec in provider:model form (repeatable)",
    )
    parser.add_argument("--max-steps", type=int, default=30)
    parser.add_argument("--max-invalid", type=int, default=3)
    parser.add_argument("--suite", type=str, default=None, help="Optional suite name for result storage")
    parser.add_argument(
        "--output-root",
        type=str,
        default=os.path.join("runs", "evals"),
        help="Directory to store evaluation outputs",
    )
    parser.add_argument(
        "--loose-json",
        action="store_true",
        help="Allow adapters to run without enforcing response schemas",
    )
    parser.add_argument(
        "--session-prefix",
        type=str,
        default=None,
        help="Optional prefix for provider session identifiers",
    )
    parser.add_argument(
        "--suite-file",
        type=str,
        default=None,
        help="YAML/JSON suite file listing DAGs, models, and overrides",
    )
    return parser.parse_args(argv)


def main(argv: List[str]) -> int:
    args = parse_args(argv)
    ensure_dotenv()

    registry = AdapterRegistry()
    exit_code = 0

    if args.suite_file:
        try:
            suite = load_suite(args.suite_file)
        except Exception as exc:
            sys.stderr.write(f"Failed to parse suite file: {exc}\n")
            return 2
        suite_name = suite.get("name") or args.suite
        defaults = suite.get("defaults", {})
        models = suite.get("models", [])
        dags = suite.get("dags", [])
        if not models or not dags:
            sys.stderr.write("Suite requires 'models' and 'dags' lists.\n")
            return 2

        for dag_entry in dags:
            dag_path = dag_entry["path"] if isinstance(dag_entry, dict) else str(dag_entry)
            if not os.path.exists(dag_path):
                sys.stderr.write(f"DAG not found: {dag_path}\n")
                exit_code = 1
                continue
            nodes = count_nodes(dag_path)
            # Resolve per-dag max steps expression
            max_steps_expr = dag_entry.get("max_steps") if isinstance(dag_entry, dict) else None
            max_steps = resolve_max_steps(max_steps_expr or defaults.get("max_steps") or args.max_steps, nodes)
            for model_entry in models:
                if isinstance(model_entry, str):
                    spec = model_entry
                    overrides = {}
                else:
                    spec = model_entry.get("name")
                    overrides = model_entry.get("overrides", {})
                if not spec:
                    sys.stderr.write("Model entry missing name\n")
                    exit_code = 1
                    continue
                strict_json = overrides.get("strict_json", defaults.get("strict_json", not args.loose_json))
                print(f"\n=== Running {spec} on {dag_path} (steps={max_steps}) ===")
                try:
                    adapter = registry.create(spec, strict_json=strict_json, **overrides)
                except AdapterError as exc:
                    sys.stderr.write(f"Failed to initialize adapter {spec}: {exc}\n")
                    exit_code = 1
                    continue
                config = EvaluationConfig(
                    dag_path=dag_path,
                    model_spec=spec,
                    max_steps=max_steps,
                    strict_json=strict_json,
                    max_invalid_responses=overrides.get("max_invalid", defaults.get("max_invalid", args.max_invalid)),
                    output_root=args.output_root,
                    suite_name=suite_name,
                    session_prefix=args.session_prefix,
                )
                runner = EvaluationRunner(adapter, config)
                try:
                    result = runner.run()
                except AdapterError as exc:
                    sys.stderr.write(f"Adapter error during run ({spec}): {exc}\n")
                    exit_code = 1
                    continue
                except Exception as exc:
                    sys.stderr.write(f"Unexpected error ({spec}): {exc}\n")
                    exit_code = 1
                    continue
                print_result_summary(result)
        return exit_code

    # Single-dag, models from CLI
    if not args.dag or not args.model:
        sys.stderr.write("Provide --dag and at least one --model, or use --suite-file.\n")
        return 2
    if not os.path.exists(args.dag):
        sys.stderr.write(f"DAG not found: {args.dag}\n")
        return 2
    strict_json_cli = not args.loose_json
    for spec in args.model:
        print(f"\n=== Running {spec} on {args.dag} ===")
        try:
            adapter = registry.create(spec, strict_json=strict_json_cli)
        except AdapterError as exc:
            sys.stderr.write(f"Failed to initialize adapter {spec}: {exc}\n")
            exit_code = 1
            continue
        config = EvaluationConfig(
            dag_path=args.dag,
            model_spec=spec,
            max_steps=args.max_steps,
            strict_json=strict_json_cli,
            max_invalid_responses=args.max_invalid,
            output_root=args.output_root,
            suite_name=args.suite,
            session_prefix=args.session_prefix,
        )
        runner = EvaluationRunner(adapter, config)
        try:
            result = runner.run()
        except AdapterError as exc:
            sys.stderr.write(f"Adapter error during run ({spec}): {exc}\n")
            exit_code = 1
            continue
        except Exception as exc:
            sys.stderr.write(f"Unexpected error ({spec}): {exc}\n")
            exit_code = 1
            continue
        print_result_summary(result)
    return exit_code


def print_result_summary(result) -> None:
    status = "SUCCESS" if result.success else "INCOMPLETE"
    print(
        f"Result: {status}\n"
        f"  Steps executed: {len(result.steps_executed)}\n"
        f"  Invalid responses: {result.invalid_responses}\n"
        f"  Total reward: {result.total_reward}\n"
        f"  Elapsed: {result.elapsed_seconds:.2f}s\n"
        f"  Output trace: {result.output_trace}\n"
    )
    if result.errors:
        print("  Errors:")
        for err in result.errors:
            print(f"    - {err}")


def load_suite(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read()
    # Try YAML first if available
    try:
        import yaml  # type: ignore

        data = yaml.safe_load(text)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    # Fallback to JSON
    import json as _json

    data = _json.loads(text)
    if isinstance(data, dict):
        return data
    raise ValueError("Suite file must parse to a mapping")


def count_nodes(dag_path: str) -> int:
    import json as _json

    with open(dag_path, "r", encoding="utf-8") as fh:
        j = _json.load(fh)
    return len(j.get("nodes", []))


def resolve_max_steps(expr, nodes: int) -> int:
    if isinstance(expr, int):
        return expr
    if isinstance(expr, str) and expr.startswith("nodes+"):
        try:
            extra = int(expr.split("+", 1)[1])
            return nodes + extra
        except Exception:
            return nodes
    try:
        return int(expr)
    except Exception:
        return nodes


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
