# Composing Synthetic DAGs From the Node Vocabulary

This repo can synthesize realistic workflow DAGs by sampling nodes from the corpus vocabulary.
These composed DAGs follow common stage patterns (e.g., QC → Trim → Align → Variant → Report) so agents can practice on fresh but plausible pipelines.

## How It Works
1. Build the catalog (optional but recommended):
   - `python scripts/build_catalog.py`
   - Generates `catalog/node_vocab.json` with a tool/label vocabulary.
2. Compose a DAG from stages or a recipe:
   - Linear: `python scripts/compose_dag.py --recipe variant-calling --out dags/synthetic/variant.json`
   - Custom: `python scripts/compose_dag.py --stages qc,trim,align,variant,report --out dags/synthetic/v1.json`
   - Branchy: `python scripts/compose_dag.py --recipe variant-calling --branchy --num-branches 3 --out dags/synthetic/variant_branchy.json`
   - Profiled: `python scripts/compose_dag.py --profile-dag dags/galaxy/wfhub_612__v12.json --out dags/synthetic/profiled.json`

If `catalog/node_vocab.json` is missing, the composer scans `dags/galaxy/*.json` instead.

## Available Recipes
- `rna-seq`: `qc, trim, align, rna-quant, report`
- `chip-seq`: `qc, align, chip-peaks, report`
- `variant-calling`: `qc, trim, align, sort-index, variant, report`
- `genome-assembly`: `qc, assembly, report`
- `metagenomics`: `qc, metagenomics, report`
- `alignment-only`: `qc, trim, align, report`

You can also pass a custom `--stages` list. Stage names are matched to the vocabulary using keywords (e.g., `trim` → `cutadapt`, `trimgalore`, `fastp`).

## Branchy Composition
- Use `--branchy` to create parallel branches with a merge and tail.
- Control branch width with `--num-branches` and per-branch body with `--branch-stages`.
- Without `--branch-stages`, the composer splits the chosen recipe into trunk/body/tail segments and uses the body for each branch.

## Profiling From a Real DAG
- `--profile-dag <path>` extracts a coarse stage sequence by topological order and label→stage mapping.
- Combine with `--branchy` to split mid-pipeline into parallel branches, then merge and report.

## Using With the Environment
- Load the composed DAG with the CLI or server:
  - `python scripts/run_env_cli.py dags/synthetic/variant.json`
  - `python scripts/mcp_server.py` then send JSON requests (`load`, `list_runnable`, `run_step`, ...).
- LLM loop (ensure `.env` contains `OPENAI_API_KEY`):
  - `python scripts/test_llm_env.py --dag dags/synthetic/variant.json --model gpt-5`

## Notes
- The environment simulates outputs per node (files are created under `runs/`).
- You can simulate stochastic failures via the JSON-RPC server: `{"method":"run_step","params":{"id": 7, "fail_rate": 0.1}}`.
- Synthetic DAGs are written under `dags/synthetic/` (ignored by Git by default).
