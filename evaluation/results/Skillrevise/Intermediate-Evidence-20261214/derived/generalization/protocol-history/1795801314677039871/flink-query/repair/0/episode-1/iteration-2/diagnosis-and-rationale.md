Derived from saved JSON. This proposal is not automatically the selected version.

{
  "labels": [
    "wrong_abstraction_level",
    "false_certainty",
    "over_specificity",
    "context_pollution"
  ],
  "evidence": [
    {
      "source": "authoring_prior",
      "snippet": "unclear_trigger at when_to_use",
      "reason": "The skill trigger is tied to a task instance or is underspecified. Describe the reusable task family and the conditions under which the skill applies."
    },
    {
      "source": "authoring_prior",
      "snippet": "missing_workflow_explicitness at procedure",
      "reason": "The skill does not expose a clear executable workflow. State the order of actions, checkpoints, and decision points explicitly."
    },
    {
      "source": "authoring_prior",
      "snippet": "missing_strict_constraints at constraints",
      "reason": "The skill lacks hard constraints that prevent brittle behavior. Add explicit do-not rules and preconditions for fragile operations."
    },
    {
      "source": "authoring_prior",
      "snippet": "over_specific_literals at skill",
      "reason": "The skill contains multiple path, file, command, or version literals. Replace literals with discovery rules unless they are verified task-family invariants."
    },
    {
      "source": "authoring_prior",
      "snippet": "context_pollution_risk at skill",
      "reason": "The skill has 1418 words, above the 220-word prior. Remove background, repeated explanations, and details that do not change execution."
    },
    {
      "source": "benchmark",
      "snippet": "Shared benchmark rollout failed official verifier (stop: end_turn)",
      "reason": "The benchmark outcome should be used as execution evidence during revision."
    },
    {
      "source": "trace",
      "snippet": "with_skill tokens=0, no_skill tokens=0",
      "reason": "The skill increases context and execution cost without enough utility gain."
    },
    {
      "source": "llm_fallback",
      "snippet": "TimeoutExpired",
      "reason": "Command '['/home/eraser/skillrevise-handoff-experiments/.venv/bin/python', '-m', 'skillrevise.llm.command']' timed out after 1200 seconds"
    }
  ],
  "causal_judgment": "The skill underperforms because its guidance shape does not match the task-family requirements.",
  "rewrite_targets": [
    "Rewrite the skill as a mid-level task-family workflow.",
    "Add input validation, fallback handling, and strict constraint checks before acting.",
    "Replace hard-coded paths, commands, and versions with conditional checks.",
    "Trim repeated or low-signal text and keep only action-driving guidance."
  ],
  "summary": "Primary failure is driven by abstraction mismatch and can be revised structurally."
}

LLM revision guided by paired-execution diagnosis, retrieved repair principles, anti-overfitting checks, verifier alignment, and utility-based acceptance.