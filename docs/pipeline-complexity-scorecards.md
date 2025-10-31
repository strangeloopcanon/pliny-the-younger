# Pipeline Complexity Scorecards
This note captures how we can surface the most complex pipelines in the repository and outlines a reproducibility scorecard that we can ship per pipeline.

## Complexity Ranking Method
We load the existing Galaxy catalog at `catalog/galaxy_catalog.json` and pull each referenced DAG from `dags/galaxy`.
For every DAG we count structural features such as total nodes and edges, tool nodes, input nodes, and unique tool identifiers.
We compute traversal metrics such as the longest path length, the maximum fan-out, and the average fan-out to capture depth and branching.
We fingerprint the DAG file itself via a SHA256 digest and build a toolset fingerprint by hashing the sorted list of tool identifiers.
We combine these signals into a scalar complexity score that prefers pipelines with more steps, richer tool diversity, and deeper execution chains.
The helper script lives at `scripts/pipeline_complexity.py` and prints a TSV table ranked by the derived score.

## Current Top Pipelines
Running `python scripts/pipeline_complexity.py --limit 5` highlights five standouts with detailed metadata.
- Pipeline `wfhub_629__v1` leads with 91 nodes, 110 edges, a longest path of 25, and 31 distinct tool versions.
- Pipeline `wfhub_607__v1` follows closely with 81 nodes, 98 edges, the same depth of 25, and 27 distinct tool versions.
- Pipeline `wfhub_1260__v1` and its updated variant `wfhub_1260__v2` tie for third, each packing 70 nodes, 87 edges, and the highest depth we have observed at 36.
- Pipeline `wfhub_1688__v1` rounds out the top five with 60 nodes, a high 98 edges, and the widest branching factor with a maximum fan-out of 12.

## Reproducibility Scorecard
Each pipeline can ship with a scorecard that records the pipeline SHA256 digest, the toolset fingerprint, the catalog path, and the structural metrics above.
We can derive declared inputs by listing the `data_input`, `data_collection_input`, and `parameter_input` nodes directly from the DAG JSON and cross-checking with the RO-Crate metadata in `harvest/workflowhub`.
Container image digests are not yet stored locally, so we should extend the harvest step to query the Galaxy Tool Shed or RO-Crate `softwareRequirements` and cache the resulting image hashes alongside the catalog.
If a pipeline specifies deterministic seeds we can pick them up from tool parameters, otherwise we should record `unknown` to make gaps explicit.
Wall-clock benchmarks remain out of scope for now, but the scorecard can link to `runs/<workflow_id>/` if we capture new telemetry later.
Once the catalog enrichment lands, the script can emit machine-readable JSON records per pipeline so we can publish the scorecards or expose them in dashboards.
