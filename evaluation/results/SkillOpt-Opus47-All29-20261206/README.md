# SkillOpt Opus 4.7 — 29-task composite

This submission combines the previously validated 15-task Opus 4.7
SkillOpt submission with the remaining 14 tasks completed on 2026-12-05/06.

- Tasks: 29
- Healthy and comparable: 29
- Passed: 18
- Failed: 11
- Candidate gate model: `tatu/claude-opus-4-7`
- Independent held-out validation/final-test split: no

## Newly completed 14 tasks

Eleven passed. Three produced healthy comparable non-passing results:

- `paratransit-routing` — 0.0
- `threejs-to-obj` — 0.0
- `tictoc-unnecessary-abort-detection` — 0.85

Infrastructure-invalid installation, Docker, and verifier-timeout attempts are
excluded from scoring and retained in the source experiment's
`failed_attempts/` directory. Canonical task definitions and scoring logic were
not changed.

`submission.json` and `tasks/*/skills/` are evaluator-facing. `run_status.json`,
`summary.csv`, and `selected_results/` contain the selected results.

## Run evidence

[TRAJECTORIES.md](TRAJECTORIES.md) links each task's original and repaired
candidate ACP trace, the exact candidate Skill snapshot, the generated Markdown
timelines, and the selected result. The repository contains 29
`tasks/<task>/original_run/` folders, 29 `tasks/<task>/repaired_run/` folders,
and 58 timelines under `trajectory_timelines/before/` and `after/`.

Each run folder contains `benchmark_result.json`, `result.json`, timing and
reward metadata, a raw ACP JSONL trace, and compressed lossless LLM and
training-row JSONL (`*.jsonl.gz`). For example,
`gzip -dc tasks/<task>/original_run/trajectory/llm_trajectory.jsonl.gz`
recovers the original LLM JSONL. `trajectory_evidence_index.json` records the
rollout IDs, repository paths, file sizes, and SHA-256 checksums.

For 11 tasks, the repaired candidate was rejected by the keep/revert gate.
Their `repaired_run/` shows the last healthy candidate attempt; the reported
score and selected Skill remain from `original_run/`. The index marks this
explicitly. The package includes one original and one repaired candidate per
task, not every intermediate or infrastructure-invalid attempt.

`evidence_index.json` retains local `experiments/...` paths for provenance and
now also supplies `repository_evidence` paths that open in this checkout.

## Candidate snapshot correction (2026-12-15)

Eleven rejected candidates previously had the reverted original bundle stored under `repaired_run/skills`. Those directories now contain the exact `inputs/skills` bytes from their recorded candidate rollout. Selected final bundles under `tasks/<task>/skills`, native scores and trajectories are unchanged. The old snapshots remain accessible at the original fixed commit. See the [correction plan](../SkillOpt/basic/process-supplement-20261215/opus/SNAPSHOT_CORRECTION_PLAN.json) for before/after hashes and same-run provenance. The evidence validator now checks the actual candidate bundle content and file hashes.
