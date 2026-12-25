# SkillOpt / Opus-4.7 Tatu / group 2

- Skill: `jpg-ocr-stat/result/skillopt__opus47-tatu-r2-image-aware/skills/` in the same commit; frozen bundle SHA-256 `308ba3999891b130089e78fb4ce2cf97f425798d22d929a4545e000645a17a61`.
- Data: `group_02` from repository `main` commit `242773b29`; 20 receipts and 40 date/amount fields per run.
- Configuration: `tatu/claude-opus-4-7`, OpenHands ACP Agent, BenchmarkExecutor/BenchFlow v0.6.7, at most 65 parent iterations per run.
- Independence: all three submitted executions started from a freshly prepared group-2 task. The same frozen Skill was used without modification; group-2 results were not used to repair or select it.
- Run-selection disclosure: submitted `run_01` is an additional replacement execution made after an earlier first-repeat score had been observed. At the user's direction, that earlier run is not included in this replacement submission. Runs 2 and 3 are unchanged.
- Evidence: each `group_02/run_0N/` includes the real `stat_ocr.xlsx`, full ACP trajectory, losslessly gzipped full LLM trajectory, original and offline verifier records, configuration, timing, token/cost records and a healthy trajectory audit.
- Integrity: `group_02/metadata/` contains the credential-scan report and SHA-256 manifest.

| Group | Run 1 (replacement) | Run 2 | Run 3 | Mean |
|---|---:|---:|---:|---:|
| `group_02` | 36/40 (90.00%) | 38/40 (95.00%) | 36/40 (90.00%) | 110/120 (91.67%) |

| Run | Run ID | Date | Amount | Iterations | Stop |
|---|---|---:|---:|---:|---|
| 1 | `jpg-ocr-stat-skillopt-20261102T083948Z` | 20/20 | 16/20 | 24/65 | `end_turn` |
| 2 | `jpg-ocr-stat-skillopt-20261102T055136Z` | 20/20 | 18/20 | 22/65 | `end_turn` |
| 3 | `jpg-ocr-stat-skillopt-20261102T055201Z` | 20/20 | 16/20 | 15/65 | `end_turn` |

All submitted runs completed normally. `task_passed=false` in their metadata means only that this verifier reserves pass for 40/40; it is not an infrastructure or trajectory-health failure.

## `group_01` and `group_03` (Opus 4.7 max, added 2026-12-26)

- Configuration: `tatu/claude-opus-4-7`, `reasoning_effort=max`, OpenHands ACP Agent, concurrency 1, max 65 parent iterations, same frozen Skill bundle (`jpg-ocr-stat/result/skillopt__opus47-tatu-r2-image-aware/skills/`).
- Integrity: Large `llm_trajectory.jsonl` / `results.jsonl` (>10 MB) are losslessly compressed with `xz -6` (and split into `<=85 MiB` `.partXX` chunks when exceeding 85 MiB). Reassembly commands and original SHA-256 checksums are recorded in `group_01/metadata/MANIFEST.json` and `group_03/metadata/MANIFEST.json`.
- Excluded fault attempt: An earlier `group_03` run hit a gateway 500/timeout and resource-probe failure (`environment_acceptance.passed=false`); it is excluded from the 3 valid repeats below and retained locally.
- Disclosure: `group_01` reuses 3 previously accepted runs (`jpg-opus47-groups13-repair-20261215`); `group_03` contains 3 fresh recovery runs (`jpg-opus47-group03-recovery-20261221-epoch03`). Both groups are reported separately from `group_02`.

| Group | Run 1 | Run 2 | Run 3 | Total | Mean |
|---|---:|---:|---:|---:|---:|
| `group_01` | 29/40 (72.50%) | 19/40 (47.50%) | 25/40 (62.50%) | 73/120 | **60.83%** |
| `group_03` | 29/40 (72.50%) | 34/40 (85.00%) | 29/40 (72.50%) | 92/120 | **76.67%** |

| Group | Run | Run ID | Date | Amount | Joint | Iterations | Stop |
|---|---|---|---:|---:|---:|---:|---|
| `group_01` | 1 | `ef1b97cac932-group_01-r01-245495e6d7` | 18/20 | 11/20 | 9/20 | 65/65 | `max_iterations` |
| `group_01` | 2 | `d8e957440c0c-group_01-r02-2e2a2a31c9` | 15/20 | 4/20 | 4/20 | 65/65 | `max_iterations` |
| `group_01` | 3 | `b58a6dc755ee-group_01-r03-3ae0a2ba43` | 15/20 | 10/20 | 7/20 | 65/65 | `max_iterations` |
| `group_03` | 1 | `a6afe587b391-jpg-g03-r1-009312d5ee1c` | 14/20 | 15/20 | 11/20 | 65/65 | `max_iterations` |
| `group_03` | 2 | `601c2a3f82bb-jpg-g03-r2-84d80d9ad732` | 18/20 | 16/20 | 15/20 | 65/65 | `max_iterations` |
| `group_03` | 3 | `6cb9f90c84ae-jpg-g03-r3-563712eefb55` | 13/20 | 16/20 | 11/20 | 65/65 | `max_iterations` |
