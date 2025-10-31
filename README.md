![Virtual Office Visualization](assets/virtual-office.gif)

## Pliny the Younger — Workflow DAG Play Environment

### Getting Started (Compose + Sample)
- Compose a branchy example and run it:
  - `python scripts/compose_dag.py --recipe variant-calling --branchy --num-branches 3 --out dags/synthetic/variant_branchy.json`
  - `python scripts/run_env_cli.py dags/synthetic/variant_branchy.json`
- Drive with an LLM (ensure `OPENAI_API_KEY`):
  - `python scripts/test_llm_env.py --dag dags/synthetic/variant_branchy.json --model gpt-5`
- Sample existing DAGs by category and size:
  - `python scripts/sample_dags.py --min-nodes 15 --max-nodes 40 --categories "Alignment,Variant calling" --limit 10 --format json`


A lightweight, file‑backed environment for interacting with real Galaxy workflow DAGs. It enforces dependency constraints, simulates tool outputs as dummy files, and exposes:

- a simple CLI for interactive play, and
- a minimal JSON‑RPC server (MCP‑style) suitable for wiring into agents, plus a ready‑to‑run LLM test using OpenAI’s Responses API (model `gpt-5`).

### Pipeline Complexity Snapshot
Here are the five richest Galaxy pipelines ranked by `scripts/pipeline_complexity.py` (full report in `docs/pipeline-complexity-report.md`).
| rank | pipeline | nodes | edges | unique tools | longest path | max fan out | score |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `wfhub_629__v1` | 91 | 110 | 31 | 25 | 7 | 362.25 |
| 2 | `wfhub_607__v1` | 81 | 98 | 27 | 25 | 7 | 327.75 |
| 3 | `wfhub_1260__v1` | 70 | 87 | 33 | 36 | 4 | 318.50 |
| 4 | `wfhub_1260__v2` | 70 | 87 | 33 | 36 | 4 | 318.50 |
| 5 | `wfhub_1688__v1` | 60 | 98 | 35 | 22 | 12 | 283.50 |

### Repo Layout
- `env/`: environment core (`GalaxyDAGEnv`), simulators, and a tiny JSON‑RPC client.
- `scripts/`: CLIs (`run_env_cli.py`, `mcp_server.py`), LLM test (`test_llm_env.py`), and helpers.
- `parsers/`: converters for Galaxy `.ga` and Nextflow DOT to DAG JSON (already used).
- `harvest/`: local, large source files (.ga/.nf). Kept out of Git; only a README and `.gitkeep` are tracked.
- `dags/`: local, generated DAG JSONs. Kept out of Git; only a README and `.gitkeep` are tracked.
- `traces/`: local rollout traces (gitignored).

### Prerequisites
- Python 3.9+
- For LLM test: `pip install openai` and `export OPENAI_API_KEY=...`

### Quick Start
- Print a prompt for a DAG:
  - `python scripts/run_env_cli.py dags/galaxy/<file>.json --print-prompt`
- Play interactively:
  - `python scripts/run_env_cli.py dags/galaxy/<file>.json`
- JSON‑RPC server (one JSON request per line):
  - `python scripts/mcp_server.py`
  - Methods: `new_session`, `load`, `get_prompt`, `list_runnable`, `run_step`, `state`, `list_nodes`, `describe_node`, `list_files`, `history`, `save_trace`.
  - `run_step` responses include a numeric `reward`: `+1` for a valid step, `0` when the workflow completes, and `-1` for invalid actions.

### LLM Test (OpenAI Responses API)
- Drive the env with `gpt-5` via the Responses API:
  - `python scripts/test_llm_env.py --model gpt-5`
  - Auto-selects a DAG (≥10 nodes) or pass `--dag <path>`.
  - Saves rollout trace under `traces/` (gitignored).

-### Multi-Provider Eval Runner
- Run smoke evals against any combination of providers:
  - `python scripts/run_model_eval.py --dag dags/galaxy/smoke-test.json --model openai:gpt-5 --model anthropic:claude-4-sonnet --model gemini:gemini-2.5-pro --model openrouter:grok-4`
- Loads API keys from `.env` (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY`).
- Stores structured outputs under `runs/evals/<suite>/<provider>/<model>/`.
- The Anthropic adapter maps `claude-4-sonnet` to the latest available API id (`claude-sonnet-4-20250514`).
- The OpenRouter adapter targets hosted models such as `grok-4` using `OPENROUTER_API_KEY`.

### Suite Runs + Summary
- Define a suite in YAML: `docs/eval-suites/galaxy-large.yaml`.
- Run it end‑to‑end and summarize:
  - `python scripts/run_model_eval.py --suite-file docs/eval-suites/galaxy-large.yaml --suite galaxy-large`
  - `python scripts/summarize_evals.py --suite galaxy-large`
- Or simply: `make evals`

### Example LLM Rollout
- Real run using `gpt-5-mini` with strict JSON schema on a ≥20‑node Galaxy DAG.
- Command: `python scripts/test_llm_env.py --dag dags/galaxy/wfhub_612__v12.json --max-steps 15 --model gpt-5-mini --strict-json`.
- Excerpt of outputs from a valid rollout (partial order means steps need not be strictly sequential):

```
Using DAG: dags/galaxy/wfhub_612__v12.json
Ran step 2; created: ['n2/outputs/pacbio_reads_collection.txt', 'n2/outputs/step.log']
Ran step 14; created: ['n14/outputs/trimmed.fastq', 'n14/outputs/step.log']
Ran step 5; created: ['n5/outputs/bits_for_hifiasm_bloom_f.txt', 'n5/outputs/step.log']
Ran step 7; created: ['n7/outputs/genomescope_model_parame.txt', 'n7/outputs/step.log']
Ran step 16; created: ['n16/outputs/pick_parameter_value.txt', 'n16/outputs/step.log']
Ran step 17; created: ['n17/outputs/compute.txt', 'n17/outputs/step.log']
Ran step 21; created: ['n21/outputs/cut.txt', 'n21/outputs/step.log']
Ran step 23; created: ['n23/outputs/parse_parameter_value.txt', 'n23/outputs/step.log']
Ran step 6; created: ['n6/outputs/homozygous_read_coverage.txt', 'n6/outputs/step.log']
Ran step 25; created: ['n25/outputs/homozygous_read_coverage.txt', 'n25/outputs/step.log']
Ran step 27; created: ['n27/outputs/hifiasm.txt', 'n27/outputs/step.log']
Ran step 33; created: ['n33/outputs/gfastats.txt', 'n33/outputs/step.log']
Ran step 3; created: ['n3/outputs/meryl_database.txt', 'n3/outputs/step.log']
Ran step 34; created: ['n34/outputs/gfastats.txt', 'n34/outputs/step.log']
Ran step 41; created: ['n41/outputs/merqury.txt', 'n41/outputs/step.log']
Saved trace: traces/wfhub_612__v12__YYYYMMDD_HHMMSS.json
```

- Each `run_step` also returns a numeric `reward` via the JSON‑RPC server: `+1` for a valid step, `0` when the workflow completes, and `-1` for invalid actions.

#### JSON‑RPC Response Shape (Reward)
- Successful `run_step` (reward separated at top level):

```
{"result": {"ok": true, "created": ["n1/outputs/first.txt"], "done": 1, "total": 2}, "reward": 1}
```

- Invalid `run_step` (error with negative reward):

```
{"error": "node 2 not runnable (dependencies incomplete)", "reward": -1}
```

- Request examples:

```
{"method":"run_step","params":{"id": 14}}
{"method":"run_step","params":{"id": 27, "fail_rate": 0.05}}
```

### Integrating Into pliny‑the‑elder
- Recommended: call the JSON‑RPC server as a subprocess and send line‑delimited JSON.
- Or import directly:
  - `from env.galaxy_env import GalaxyDAGEnv`
  - `from env.client import EnvClient` (tiny client for `mcp_server.py`).

### How Prompting Works (Step‑by‑Step Loop)
- System prompt (fixed intent):
  - You are an assistant executing a scientific workflow represented as a DAG.
  - Constraints: only pick IDs from `runnable_ids`; each step completes and produces files; goal is to finish the workflow.
  - Output strictly one JSON object: `{"action":"run_step","id": <int>}` or `{"action":"finish"}`.
- User prompt (per step):
  - Task summary from the env (name, node/edge counts, first N steps `preds -> id`).
  - Live state: `done_ids`, `runnable_ids`, `total_nodes`, and `history`.
- Loop: model proposes next action → env executes → state updates → repeat until done or a limit. The list of steps is a structural summary, not a fixed order.

Plan vs. step‑by‑step:
- Default: safer step‑by‑step (single action per turn).
- Optional: you can extend the server to accept `{ "action":"plan", "ids": [..] }`, execute until blocked, then re‑prompt — useful if you prefer multi‑step planning.

### Data Policy: harvest/ and dags/
- These directories can be very large. We do not commit the full DAG corpus.
- Tracked under `dags/`: only `galaxy/smoke-test.json` (for tests) and curated synthetic examples under `dags/synthetic/`.
- Keep harvested `.ga` files (under `harvest/`) and the full generated DAG JSONs (under `dags/galaxy/`) locally.
- “Regenerate data” in docs means: if setting up on a fresh machine, you can run the provided scripts to reconstruct local data. If you already have them, you do not need to rerun.
- For sharing the full corpus, publish as a release artifact or separate data repo with a manifest (recommended) instead of pushing to Git.

### Data Flow (Galaxy)
- Harvest: `scripts/fetch_workflowhub_ga.py` → writes `.ga` to `harvest/workflowhub/ga/` and a `ga_manifest.json`.
- Build DAGs: `scripts/build_galaxy_dags.py` → reads `harvest/.../*.ga`, writes DAG JSONs to `dags/galaxy/` and `dags/galaxy_manifest.json`.
- Play: `env/galaxy_env.py` (via `scripts/run_env_cli.py` or `scripts/mcp_server.py`) loads DAGs from `dags/galaxy/` only (harvest not needed at runtime).

Should you commit these folders?
- `harvest/`: No — local sources, large. Keep only its README and `.gitkeep` tracked.
- `dags/`: No — generated, large. Keep only its README and `.gitkeep` tracked.

### Script Map (how things connect)
- `scripts/fetch_workflowhub_ga.py` → writes Galaxy `.ga` files into `harvest/workflowhub/ga/` (local only).
- `scripts/build_galaxy_dags.py` → reads `harvest/.../*.ga`, writes DAG JSONs into `dags/galaxy/` (local only).
- `scripts/run_env_cli.py` / `scripts/mcp_server.py` → load DAGs from `dags/galaxy/` and “play” them.
- `scripts/test_llm_env.py` → launches the env and drives it with OpenAI Responses API (`gpt-5`).
- `scripts/build_catalog.py` → scans DAGs and builds a node vocabulary + summary in `catalog/` and docs.
- `scripts/compose_dag.py` → composes realistic synthetic DAGs from the vocabulary (see `docs/composing-from-vocab.md`).
- `scripts/sample_dags.py` → samples DAGs by size/keywords/categories for benchmarks or demos.

### Synthetic DAGs (Compose + Sample)
- Compose realistic pipelines from the node vocabulary:
  - Linear: `python scripts/compose_dag.py --recipe variant-calling --out dags/synthetic/variant.json`
  - Branchy (fan‑out/fan‑in): `python scripts/compose_dag.py --recipe variant-calling --branchy --num-branches 3 --out dags/synthetic/variant_branchy.json`
  - Profile from a real DAG: `python scripts/compose_dag.py --profile-dag dags/galaxy/wfhub_612__v12.json --out dags/synthetic/profiled.json`
- Sample existing DAGs for demos/benchmarks:
  - `python scripts/sample_dags.py --min-nodes 15 --max-nodes 40 --categories "Alignment,Variant calling" --limit 10 --format json`
- See `docs/composing-from-vocab.md` for details. Synthetic DAGs are written to `dags/synthetic/`.

### Notes
- Multiple valid rollouts exist (partial‑order constraints). Use server sessions to branch and explore.
- Outputs are named by tool keywords (e.g., `aligned.bam`, `variants.vcf`, `report.html`).
- Secrets: `.env` is gitignored. Never commit keys.

### Visualization
- Generate a shareable animated GIF of the "Virtual Office" with animated flows:
  - `make viz-gif`
- See `docs/virtual-office-visualization.md` for concept and options.

### At a Glance (Flow Diagram)

```
┌───────────────────────────┐     ┌────────────────────────┐     ┌──────────────────────────┐     ┌─────────────────────┐
│ WorkflowHub (TRS/RO‑Crate)│ --> │ harvest/workflowhub/ga │ --> │  dags/galaxy/*.json       │ --> │  Environment (play)  │
└─────────────┬─────────────┘     └──────────┬─────────────┘     └──────────┬──────────────┘     └──────────┬──────────┘
              │                                (build_galaxy_dags.py)        │                                │
              │ (fetch_workflowhub_ga.py)                                     │ (run_env_cli / mcp_server)     │
              ▼                                                               ▼                                ▼
        ga_manifest.json                                             galaxy_manifest.json                 traces/*.json
```
