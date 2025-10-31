# Galaxy Pipeline Complexity Report
This report captures the highest complexity Galaxy workflows ranked by `scripts/pipeline_complexity.py`.

## Top Fifteen Workflows
| rank | pipeline | nodes | edges | tool nodes | unique tools | longest path | max fan out | avg fan out | dag sha256 (8) | toolset sha256 (8) | score |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `wfhub_629__v1` | 91 | 110 | 85 | 31 | 25 | 7 | 1.209 | `0af21be9` | `baa9f474` | 362.25 |
| 2 | `wfhub_607__v1` | 81 | 98 | 78 | 27 | 25 | 7 | 1.210 | `703946d8` | `b91fd97d` | 327.75 |
| 3 | `wfhub_1260__v1` | 70 | 87 | 68 | 33 | 36 | 4 | 1.243 | `c18641e9` | `c1fa1b75` | 318.50 |
| 4 | `wfhub_1260__v2` | 70 | 87 | 68 | 33 | 36 | 4 | 1.243 | `652d330e` | `c1fa1b75` | 318.50 |
| 5 | `wfhub_1688__v1` | 60 | 98 | 53 | 35 | 22 | 12 | 1.633 | `43ecca14` | `9dabfac2` | 283.50 |
| 6 | `wfhub_1487__v1` | 75 | 69 | 65 | 23 | 15 | 3 | 0.920 | `694e897f` | `4c83ef18` | 268.75 |
| 7 | `wfhub_1487__v2` | 75 | 69 | 65 | 23 | 15 | 3 | 0.920 | `b3381c8a` | `4c83ef18` | 268.75 |
| 8 | `wfhub_641__v11` | 69 | 78 | 52 | 26 | 12 | 11 | 1.130 | `2c7090fc` | `b16df0ac` | 252.75 |
| 9 | `wfhub_641__v2` | 69 | 78 | 52 | 26 | 12 | 11 | 1.130 | `326c10c8` | `b16df0ac` | 252.75 |
| 10 | `wfhub_641__v3` | 69 | 78 | 52 | 26 | 12 | 11 | 1.130 | `393a892c` | `b16df0ac` | 252.75 |
| 11 | `wfhub_641__v26` | 69 | 78 | 52 | 26 | 12 | 11 | 1.130 | `7029d06f` | `b16df0ac` | 252.75 |
| 12 | `wfhub_641__v10` | 69 | 78 | 52 | 26 | 12 | 11 | 1.130 | `886eb146` | `b16df0ac` | 252.75 |
| 13 | `wfhub_641__v4` | 69 | 78 | 52 | 26 | 12 | 11 | 1.130 | `1f079b15` | `b16df0ac` | 252.75 |
| 14 | `wfhub_641__v21` | 69 | 78 | 52 | 26 | 12 | 11 | 1.130 | `041b0c11` | `b16df0ac` | 252.75 |
| 15 | `wfhub_641__v8` | 69 | 78 | 52 | 26 | 12 | 11 | 1.130 | `49bf5c67` | `b16df0ac` | 252.75 |

## Observations
- Version families such as `wfhub_641` and `wfhub_1260` cluster together with identical structure fingerprints and only the DAG hash changing between releases.
- `wfhub_1688__v1` shows the widest branching factor with a maximum fan out of twelve despite fewer total nodes.
- Toolset fingerprints collapse across versions, which confirms that structural changes, not tool substitutions, explain the different DAG hashes in these cases.

## Full TSV Export
The complete ranked table for all 1203 Galaxy workflows is stored at `docs/pipeline-complexity-metrics.tsv` for downstream analysis.
