Generated DAG JSONs live here. A large set of Galaxy DAGs is included for convenience, and synthetic examples may also be tracked under `dags/synthetic/`.

Galaxy DAGs (recommended first):
- Convert all harvested .ga files:
  - python scripts/build_galaxy_dags.py
- Output files: dags/galaxy/*.json
- Manifest: dags/galaxy_manifest.json

Nextflow DAGs (optional, requires Nextflow + Java):
- Build from WorkflowHub projects:
  - python scripts/build_nextflow_dags.py
- Build from nf-core projects:
  - python scripts/build_nfcore_dags.py
- Output files: dags/nextflow/*.json, dags/nextflow_nfcore/*.json

Notes:
- DAGs are re-creatable from harvest, but you don’t need to rebuild if you already have them locally.
- Use `scripts/build_catalog.py` to summarize DAG sizes and build a node vocabulary.
- Compose new synthetic DAGs from the vocabulary with `scripts/compose_dag.py` (see `docs/composing-from-vocab.md`).
