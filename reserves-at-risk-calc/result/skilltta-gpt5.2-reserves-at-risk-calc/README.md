# SkillTTA reserves-at-risk-calc results

Model: gpt-5.2@AIHUBMIX-default through Tatu https://maas.tatucloud.com/deployer/coding_tatu/v1, reasoning effort xhigh, OpenHands executor.

The official A-2023 training split was used for diagnosis, two iterative repair rounds, and candidate selection. Round 1 and round 2 both scored 23/43. The tie rule selected round 2. That frozen Skill was used unchanged for the three holdouts.

| Split | Role | Score |
|---|---|---:|
| A-2023 | Candidate round 1 | 23/43 |
| A-2023 | Selected round 2 | 23/43 |
| B-2023 | Holdout, country shift | 24/43 |
| A-2025 | Holdout, year shift | 23/43 |
| B-2025 | Holdout, country and year shift | 23/43 |

The three holdouts scored 70/129 (54.26%). Verifier replay matched every recorded score. Environment acceptance evidence is in audit/environment/. Run artifacts, workbooks, executor requests, raw ACP/LLM trajectories, and verifier outputs are under runs/. Training inputs and the original failed workbook/trajectory are under evidence/original-skill-training/. All diagnosis, mapping, synthesis, repair calls, and preserved failed attempts are under training-attempts/.

All five OpenHands runs reached the configured 60-iteration limit. Their trajectories and results are included for review. This reports the executor termination state and does not claim a natural completion message.

- skills/ contains the frozen round-2 bundle used for holdout evaluation.
- summary.json contains per-run IDs, hashes, model configuration, and scores.
- trajectory_timelines/ contains Markdown conversions of the five method-skill ACP trajectories and their index.
- SHA256SUMS covers all packaged files except itself.
