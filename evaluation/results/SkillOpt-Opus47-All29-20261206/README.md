# SkillOpt Opus 4.7 — 29-task composite

This compact submission combines the previously validated 15-task Opus 4.7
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
`summary.csv`, and `selected_results/` contain the selected compact results.
`evidence_index.json` records provenance paths in the source experiment
workspace; the full raw jobs are not duplicated into this compact package.
