# SkillGrad GPT-5.2 xhigh RaR repair and frozen-S5 evaluation

This task-local entry indexes the separate SkillGrad RaR batch. It does not
supersede other methods or older MAIN31 experiments.

Canonical method evidence: [evaluation/results/SkillGrad/gpt52_xhigh_rar_generalization_accepted](/evaluation/results/SkillGrad/gpt52_xhigh_rar_generalization_accepted/README.md).
Repair updates:23,17,27,16,43/43, S0→S5. Full frozen Skill:
[S5](/evaluation/results/SkillGrad/gpt52_xhigh_rar_generalization_accepted/tasks/reserves-at-risk-calc/repaired_skill/).
Native D/M/P and per-update evidence:
[repair](/evaluation/results/SkillGrad/gpt52_xhigh_rar_generalization_accepted/training/repair/), [runs](/evaluation/results/SkillGrad/gpt52_xhigh_rar_generalization_accepted/training/runs/).

Required frozen-S5 evaluation is3 independent runs for each of train,
group_01,group_02,group_03. Existing final-S5 train and held-out runs count as
repetition1 only. Repetitions2 and3 are IN_PROGRESS; five repair updates are not
repeated evaluations. See the [evaluation index](../../evaluation/results/methods/skillgrad-gpt5.2-xhigh-3repeats/README.md).

Original batch acceptance PASS_WITH_DOCUMENTED_LIMITATION is preserved;
three-repeat completion is not claimed until all12 results are present.
