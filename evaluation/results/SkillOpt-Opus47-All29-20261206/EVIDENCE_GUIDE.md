# Evidence guide

`submission.json` is the evaluator-facing file. Each repaired Skill bundle is under `tasks/<task>/skills/`.

`summary.csv` and `run_status.json` contain the selected score, health classification, rounds, decisions, and source run for all 29 tasks.

`evidence_index.json` maps every selected task to its immutable raw method directory, repair loop, baseline, source task, terminal logs, and all valid or invalid rollout job directories. Those raw directories contain optimizer inputs and full replies, diagnosis samples, candidate Skill packages, gate results, executor trajectories, verifier stdout/results, and keep/revert reasons.

The paths in `evidence_index.json` refer to the source experiment workspace.
This upload is the compact evaluator package and does not duplicate every raw
job directory.

The experiment did not create an independent validation split or independent final-test split. Tasks listed in `final_result_run_overrides` use a separate execution of the frozen selected Skill for the reported score, but it still uses the same task inputs and is not held out. This limitation is recorded explicitly rather than inferred as held-out evaluation.

This 29-task composite places the previously submitted 15 tasks first and the newly completed 14 tasks second. The original 15 selections are unchanged from the validated JPG-refreshed composite.
All 14 new tasks have healthy comparable method results. Infrastructure-invalid installation, Docker, and verifier-timeout attempts are preserved under experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/failed_attempts and are not scored as model failures.
Experiment-local task snapshots only adjust infrastructure timeouts, pip retry behavior, or a no-op Docker cache-bust. Canonical task definitions and scoring logic are unchanged.
Candidate acceptance and the reported score use the same task gate except for the separately frozen JPG execution; there is no independent held-out validation or final-test split.
