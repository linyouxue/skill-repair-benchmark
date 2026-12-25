# SkillRevise GPT-5.2 xhigh

Three fresh held-out runs per split. Training used the prior frozen bundle; training effort was not explicitly set. Evaluation xhigh was injected at LiteLLM; upstream effort is not independently verified. .xz files decompress with xz -d. Personal paths and credentials are redacted. Validator results and missing items are recorded per run.

| Split | Repeat | Score | Evidence | Validator |
|---|---:|---:|---|---|
| group_01 | 1 | 0.558140 | [reserves-at-risk-calc-group_01-xhigh-repeat_01-409e993ec6b4](group_01/run_01/run.json) | True |
| group_01 | 2 | 0.534884 | [reserves-at-risk-calc-group_01-xhigh-repeat_02-82f4fabbbaa6](group_01/run_02/run.json) | True |
| group_01 | 3 | 1.000000 | [reserves-at-risk-calc-group_01-xhigh-repeat_03-3fd0da10ba32](group_01/run_03/run.json) | True |
| group_02 | 1 | 1.000000 | [reserves-at-risk-calc-group_02-xhigh-repeat_01-7043e96b97c8](group_02/run_01/run.json) | True |
| group_02 | 2 | 1.000000 | [reserves-at-risk-calc-group_02-xhigh-repeat_02-f41196c2d2b1](group_02/run_02/run.json) | True |
| group_02 | 3 | 0.000000 | [reserves-at-risk-calc-group_02-xhigh-repeat_03-1cdecd5e9395](group_02/run_03/run.json) | True |
| group_03 | 1 | 0.534884 | [reserves-at-risk-calc-group_03-xhigh-repeat_01-f74a95cd477e](group_03/run_01/run.json) | True |
| group_03 | 2 | 0.000000 | [reserves-at-risk-calc-group_03-xhigh-repeat_02-c708ea5de0f7](group_03/run_02/run.json) | True |
| group_03 | 3 | 1.000000 | [reserves-at-risk-calc-group_03-xhigh-repeat_03-2e0052b276bc](group_03/run_03/run.json) | True |

## Zero outcomes and recovery
- group_02 repeat 3: missing_workbook; all 43 items incorrect.
- group_03 repeat 2: ok; all 43 items incorrect.

Missing source/JAR or workbook and unverified fields are listed in individual run.json. No evidence was reconstructed.

**Effort verification caveat:** All 18 original LLM trajectories report `response.body.reasoning.effort = high` for every serialized provider response. The batch requested xhigh in the LiteLLM deployment, but the outbound upstream request effort was not captured. Therefore these are historical scored runs with xhigh requested and high response echo, NOT confirmed xhigh measurements; exclude from verified-xhigh comparisons pending independent confirmation. No paid replay was performed.

## Completion evidence correction

All nine native result.json records report n_skill_invocations=0. Structured finish is determined from the last serialized LLM response output, not the ACP tool kind. Early end_turn without finish remains explicitly marked; the raw records do not establish the exact cause.
