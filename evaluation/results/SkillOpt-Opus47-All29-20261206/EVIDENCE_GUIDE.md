# Evidence guide

`submission.json` is the evaluator-facing file. Each repaired Skill bundle is under `tasks/<task>/skills/`.

`summary.csv` and `run_status.json` contain the selected score, health classification, rounds, decisions, and source run for all 29 tasks.

`evidence_index.json` maps every selected task to its immutable source method directory, repair loop, baseline, source task, terminal logs, and rollout job directories. Its `repository_evidence` field links to the uploaded original/repaired runs and timelines. The `experiments/...` paths remain source provenance and are not repository links.

`trajectory_evidence_index.json` supplies the exact 29 original/repaired rollout pairs, SHA-256 file checksums, selected-result rollout ID, and whether the repaired candidate was selected or rejected. `TRAJECTORIES.md` is the clickable task-by-task index. Each run folder has raw ACP and losslessly gzipped LLM and training-row JSONL plus score/timing metadata. The 58 Markdown timelines were generated from those ACP files by `tools/export_upload_trajectories.py` and indexed at `trajectory_timelines/trajectory_timeline_index.json`.

The uploaded evidence covers the 29 original runs and one repaired candidate per task. It does not duplicate every intermediate gate attempt, optimizer transcript, or infrastructure-invalid run from the source workspace. For 11 reverted tasks, the `repaired_run` is a rejected candidate and the reported score comes from `original_run`.

The experiment did not create an independent validation split or independent final-test split. Tasks listed in `final_result_run_overrides` use a separate execution of the frozen selected Skill for the reported score, but it still uses the same task inputs and is not held out. This limitation is recorded explicitly rather than inferred as held-out evaluation.

This 29-task composite places the previously submitted 15 tasks first and the newly completed 14 tasks second. The original 15 selections are unchanged from the validated JPG-refreshed composite.
All 14 new tasks have healthy comparable method results. Infrastructure-invalid installation, Docker, and verifier-timeout attempts are preserved under experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/failed_attempts and are not scored as model failures.
Experiment-local task snapshots only adjust infrastructure timeouts, pip retry behavior, or a no-op Docker cache-bust. Canonical task definitions and scoring logic are unchanged.
Candidate acceptance and the reported score use the same task gate except for the separately frozen JPG execution; there is no independent held-out validation or final-test split.
