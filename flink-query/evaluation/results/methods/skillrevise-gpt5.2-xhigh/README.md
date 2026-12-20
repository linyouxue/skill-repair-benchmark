# SkillRevise GPT-5.2 xhigh

Three fresh held-out runs per split. Training used the prior frozen bundle; training effort was not explicitly set. Evaluation xhigh was injected at LiteLLM; upstream effort is not independently verified. .xz files decompress with xz -d. Personal paths and credentials are redacted. Validator results and missing items are recorded per run.

| Split | Repeat | Score | Evidence | Validator |
|---|---:|---:|---|---|
| scale | 1 | 0.956949 | [flink-query-scale-xhigh-repeat_01-8f8fcbb0752d](scale/flink-query-scale-xhigh-repeat_01-8f8fcbb0752d/run.json) | True |
| scale | 2 | 0.996979 | [flink-query-scale-xhigh-repeat_02-d0300ac50fce](scale/flink-query-scale-xhigh-repeat_02-d0300ac50fce/run.json) | True |
| scale | 3 | 0.998489 | [flink-query-scale-xhigh-repeat_03-ed74b1494e30](scale/flink-query-scale-xhigh-repeat_03-ed74b1494e30/run.json) | True |
| stages | 1 | 0.000000 | [flink-query-stages-xhigh-repeat_01-6cc5c0967e42](stages/flink-query-stages-xhigh-repeat_01-6cc5c0967e42/run.json) | True |
| stages | 2 | 0.825529 | [flink-query-stages-xhigh-repeat_02-400f55b071aa](stages/flink-query-stages-xhigh-repeat_02-400f55b071aa/run.json) | True |
| stages | 3 | 0.998489 | [flink-query-stages-xhigh-repeat_03-1d4820e8e3b3](stages/flink-query-stages-xhigh-repeat_03-1d4820e8e3b3/run.json) | True |
| combined | 1 | 0.000000 | [flink-query-combined-xhigh-repeat_01-60912a79c306](combined/flink-query-combined-xhigh-repeat_01-60912a79c306/run.json) | True |
| combined | 2 | 0.000000 | [flink-query-combined-xhigh-repeat_02-104ca811c25c](combined/flink-query-combined-xhigh-repeat_02-104ca811c25c/run.json) | True |
| combined | 3 | 0.788897 | [flink-query-combined-xhigh-repeat_03-302ae30862a2](combined/flink-query-combined-xhigh-repeat_03-302ae30862a2/run.json) | True |

## Zero outcomes and recovery
- combined repeat 1: candidate_compile_error; see original verifier logs for compiler/runtime error.
- combined repeat 2: candidate_compile_error; see original verifier logs for compiler/runtime error.
- First ACP connection timed out before prompt; same rollout later recovered. Count once.
- stages repeat 1: candidate_runtime_error_or_timeout; see original verifier logs for compiler/runtime error.

Missing source/JAR or workbook and unverified fields are listed in individual run.json. No evidence was reconstructed.

## Zero outcomes and recovery
- combined repeat 1: candidate_compile_error; see original verifier logs for compiler/runtime error.
- combined repeat 2: candidate_compile_error; see original verifier logs for compiler/runtime error.
- First ACP connection timed out before prompt; same rollout later recovered. Count once.
- stages repeat 1: candidate_runtime_error_or_timeout; see original verifier logs for compiler/runtime error.

Missing source/JAR or workbook and unverified fields are listed in individual run.json. No evidence was reconstructed.

**Effort verification caveat:** All 18 original LLM trajectories report `response.body.reasoning.effort = high` for every serialized provider response. The batch requested xhigh in the LiteLLM deployment, but the outbound upstream request effort was not captured. Therefore these are historical scored runs with xhigh requested and high response echo, NOT confirmed xhigh measurements; exclude from verified-xhigh comparisons pending independent confirmation. No paid replay was performed.
