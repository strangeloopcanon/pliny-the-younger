# Status Report — 2025-08-26.

## Repo Status.
Branch main is up to date on origin.
Tests pass with pytest showing 3 passing tests.
Key modules compile without syntax errors.

## LLM Validation.
Validated with gpt-5-mini on a 55 node real DAG with strict JSON.
Validated with gpt-5-mini on a branchy synthetic DAG with strict JSON.
Traces are saved under traces which is gitignored.

## Environment And Server.
run_step returns a reward at the top level with +1 for a valid step 0 on completion and -1 for invalid actions.
fail_rate is supported to simulate stochastic failures per step.
plan method exists on the server and client for multi step execution until blocked.

## Tools Added.
scripts/build_catalog.py builds a local catalog with per DAG stats node vocabulary and docs catalog.md.
scripts/compose_dag.py composes linear or branchy synthetic DAGs and can profile stage sequences from a real DAG.
scripts/sample_dags.py samples DAGs by size keywords and inferred categories.

## Simulators.
Outputs are richer for common tools including BAM plus BAI VCF plus VCF.GZ plus TBI MultiQC report plus data and salmon or kallisto quant outputs.
fail_rate raises errors before creating outputs to simulate failures.

## Data Policy.
Tracked under dags only galaxy smoke-test.json and everything under dags synthetic.
Full corpus under dags galaxy is local only and removed from Git history in the last cleanup commit.
catalog JSONs are local and gitignored while docs catalog.md is committed.

## Synthetic Examples Tracked.
dags synthetic rnaseq_linear.json is a linear RNA seq example.
dags synthetic variant_branchy.json is a branchy variant calling example with merge.
dags synthetic profiled.json is profiled from a real DAG stage sequence.
dags synthetic variant_v1.json is a composed linear example from the vocabulary.

## How To Run.
Compose branchy DAG with python scripts slash compose_dag.py double dash recipe variant calling double dash branchy double dash num branches 3 double dash out dags slash synthetic slash variant_branchy.json.
Run the environment CLI with python scripts slash run_env_cli.py dags slash synthetic slash variant_branchy.json.
Drive with an LLM using python scripts slash test_llm_env.py double dash dag dags slash synthetic slash variant_branchy.json double dash model gpt-5.
Sample DAGs with python scripts slash sample_dags.py double dash min nodes 15 double dash max nodes 40 double dash categories quoted Alignment comma Variant calling quoted double dash limit 10 double dash format json.
Build the catalog with python scripts slash build_catalog.py.

## Next Steps Optional.
Publish a zipped corpus and manifest as a GitHub Release for easy download.
Add more curated synthetic examples for metagenomics and ChIP seq if desired.
Consider estimating branch width from a real DAG profile if needed.

