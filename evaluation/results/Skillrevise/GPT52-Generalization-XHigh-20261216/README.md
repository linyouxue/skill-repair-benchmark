# SkillRevise GPT-5.2 xhigh generalization

This batch contains 18 fresh held-out executions: three per split for Flink and Reserves. It reuses the previously frozen Skill bundles; no retraining, score-based replacement, or mixing with earlier results. Paper anonymization was excluded pending a dataset update.

All 18 evaluation records identify `reasoning_effort=xhigh` and `reasoning_effort_source=litellm_deployment`. The launcher supplies xhigh as a LiteLLM deployment parameter on the GPT-5.2 route, rather than as an ACP option (which OpenHands does not advertise). The executor-side ACP effort field is therefore null by design. The Tatu API accepted a separate explicit xhigh probe. These checks establish the run configuration, not independent per-request confirmation of the upstream service's internal inference setting.

| Task | Split | Repeat 1 | Repeat 2 | Repeat 3 | Mean |
|---|---|---:|---:|---:|---:|
| Flink | scale | 95.69% | 99.70% | 99.85% | 98.41% |
| Flink | stages | 0.00% | 82.55% | 99.85% | 60.80% |
| Flink | combined | 0.00% | 0.00% | 78.89% | 26.30% |
| Reserves | group_01 | 55.81% | 53.49% | 100.00% | 69.77% |
| Reserves | group_02 | 100.00% | 100.00% | 0.00% | 66.67% |
| Reserves | group_03 | 53.49% | 0.00% | 100.00% | 51.16% |

Zeroes are scored outcomes. The combined third repeat recovered from a pre-prompt connection timeout and returned a valid score. See `progress-all.json` for unrounded scores. Raw trajectories are included by the evidence supplement.

## Evidence supplement

- [Flink](../../../../flink-query/evaluation/results/methods/skillrevise-gpt5.2-xhigh/README.md)
- [Reserves](../../../../reserves-at-risk-calc/evaluation/results/methods/skillrevise-gpt5.2-xhigh/README.md)

**Effort verification caveat:** All 18 original LLM trajectories report `response.body.reasoning.effort = high` for every serialized provider response. The batch requested xhigh in the LiteLLM deployment, but the outbound upstream request effort was not captured. Therefore these are historical scored runs with xhigh requested and high response echo, NOT confirmed xhigh measurements; exclude from verified-xhigh comparisons pending independent confirmation. No paid replay was performed.

## Verified training repeats (six new runs)

- [Flink repair](../../../../flink-query/result/skillrevise-gpt5.2-xhigh/evidence/verified-xhigh-train-retests/README.md): 99.85% ± 0.00%.
- [Reserves train](../../../../reserves-at-risk-calc/result/skillrevise-gpt5.2-xhigh/evidence/verified-xhigh-train-retests/README.md): 33.33% ± 57.74%.

Actual outbound fields and all serialized successful response echoes were xhigh. The existing held-out historical scores are not verified xhigh.
