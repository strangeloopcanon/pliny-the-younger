Generated DAG JSONs live here (gitignored by default). Keep your DAGs locally; do not commit them.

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
- DAGs are re-creatable, but you don’t need to rebuild if you already have them locally.
- Use scripts/build_catalog.py to summarize DAG sizes.
