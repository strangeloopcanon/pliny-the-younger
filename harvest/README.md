Generated source data lives here (gitignored by default). Keep your downloaded files locally; do not commit them.

Subdirectories created by scripts:
- workflowhub/ga/: raw Galaxy .ga files (JSON) from WorkflowHub TRS/RO‑Crate
- workflowhub/nf/: extracted Nextflow projects (optional)
- nfcore/: nf-core Nextflow repos (optional)

Regenerate Galaxy descriptors:
- python scripts/fetch_workflowhub_ga.py --limit 0 --delay 0.1

Regenerate Nextflow projects (optional):
- python scripts/fetch_workflowhub_nf.py --aggressive --limit 0 --delay 0.1
- python scripts/fetch_nfcore.py --include rnaseq,methylseq --max-items 2   # GitHub token recommended

Notes:
- These assets can be large and are intentionally not committed.
- You generally do not need to re-harvest if you already have files locally; the scripts are for first‑time setup or refresh.
- See ENVIRONMENT.md and README.md for how DAGs are built and used.
