# SkillTTA reserves-at-risk-calc

Three accepted rollouts per split with the frozen round-2 Skill, OpenHands, Tatu gpt-5.2@AIHUBMIX-default and xhigh reasoning effort.

| Split | Correct items per rollout (out of 43) | Mean accuracy |
| --- | --- | --- |
| train | 23, 22, 22 | 51.94% |
| group_01 | 24, 7, 27 | 44.96% |
| group_02 | 23, 22, 23 | 52.71% |
| group_03 | 23, 26, 23 | 55.81% |

Holdout accuracy across nine rollouts was 198/387 (51.16%).

summary.json records the selected repetitions, invalid attempts, retry links, scores, termination states, and packaged evidence paths.
Runs that reached the 60-iteration budget retain the original executor termination state. Accepted runs have a readable workbook and matching verifier replay. The previous training candidate is included in the historical records.
task_exports/ contains the exact per-split inputs and verifier. audit/environment/ contains official reference acceptance evidence.
SHA256SUMS covers all packaged files except itself.
