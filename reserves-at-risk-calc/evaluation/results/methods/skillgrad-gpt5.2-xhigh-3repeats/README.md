# SkillGrad GPT-5.2 xhigh RaR three-repeat evaluation

All train/group_01/group_02/group_03 evaluations use the same frozen S5.
Each repetition starts an independent native Agent Session/workspace. Repeat1
comes from the accepted original batch;8 repeat2/3 evaluations are IN_PROGRESS.
No D/M/P is run and no failed score is rerun to improve it.

Task export entry: `reserves-at-risk-calc/evaluation/prepare_task.py`.
Export each split to a separate task root, then use native BenchmarkExecutor,
GPT-5.2 TATU AZUREOPENAI-default Chat Completions xhigh and original60-iteration
budget. Environment and credentials are supplied by the existing approved local
runner, never this public archive.

[Per-repetition index](runs.csv), [machine status](/evaluation/results/SkillGrad/gpt52_xhigh_rar_generalization_accepted/REPETITION_STATUS.json),
[full native evidence](/evaluation/results/SkillGrad/gpt52_xhigh_rar_generalization_accepted/README.md).

The historical missing process-exit-code limitation remains disclosed. Original
round1 verifier recovery is a repair-history result, not a frozen-S5 replicate.
