# DAG Play Environment

This adds a lightweight environment for playing Galaxy DAGs (from `dags/galaxy/`). It enforces dependencies, simulates step outputs as dummy files, and exposes both a CLI and a minimal JSON-RPC server you can drive from tools/agents.

## Components
- `env/galaxy_env.py`: `GalaxyDAGEnv` core class (load → reset → list_runnable → run_step → state).
- `env/simulators.py`: tiny tool-name → dummy outputs mapping (FASTQ/BAM/VCF/HTML/etc.).
- `scripts/run_env_cli.py`: interactive CLI to play a single DAG.
- `scripts/mcp_server.py`: minimal JSON-RPC over stdin/stdout with sessions and methods: `new_session`, `use_session`, `list_sessions`, `load`, `get_prompt`, `list_runnable`, `run_step`, `state`, `reset`, `list_files`, `history`, `save_trace`.

## Quick Start
1) Pick a DAG JSON (e.g., `dags/galaxy/wfhub_2__v1.json`).
2) CLI play:
   - `python scripts/run_env_cli.py dags/galaxy/<file>.json` (prints a prompt and lets you run steps)
   - Commands: `list`, `run_step <id>`, `state`, `quit`
3) JSON-RPC (one JSON per line):
   - `python scripts/mcp_server.py`
   - Send: `{ "method":"new_session" }` then `{ "method":"load", "params": { "dag": "dags/galaxy/<file>.json" } }`
   - Then: `get_prompt` → `list_runnable` → `run_step {"id": <id>}` → `state` → `list_files` → `history` → repeat until complete. Use `new_session` to branch and explore alternative rollouts.

## Filesystem layout
- Each session creates a run folder: `runs/<dag_basename>/<timestamp>/`.
- For each executed node `n<ID>/`, the env creates `inputs/` (symlinks to predecessor outputs) and `outputs/` (dummy files like `aligned.bam`, `variants.vcf`, `report.html`, etc.).

## Prompt Format
`GalaxyDAGEnv.prompt()` returns a concise instruction with:
- name, node/edge counts
- rule: only runnable steps may be executed
- step list: `id: label; preds -> id`

## Notes
- The environment is deterministic and fast; no real compute.
- You can filter for larger DAGs (e.g., ≥10 nodes) for more interesting play.
- Multiple sessions let you explore different valid topological orders (rollouts). Treat DAGs as constraints; there is no single “ground truth” order.
- Extend `env/simulators.py` to customize dummy output names per tool.
