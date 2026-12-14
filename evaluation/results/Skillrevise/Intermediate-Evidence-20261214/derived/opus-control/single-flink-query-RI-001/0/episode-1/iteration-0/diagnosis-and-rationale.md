Derived from saved JSON. This proposal is not automatically the selected version.

{
  "labels": [
    "wrong_abstraction_level",
    "over_generality"
  ],
  "evidence": [
    {
      "source": "skill",
      "snippet": "Semantic Contract Gate for Keyed Event Aggregations ... Contributing-event predicate ... Output-eligibility predicate ... Likewise, receiving a completion event does not by itself create an aggregate",
      "reason": "Workflow 2's completion-event guidance stays at an abstract 'lifecycle/completion event' level. It never tells the implementer how to pick the specific completion event type when the lifecycle has several terminal states (FINISH vs FAIL vs KILL vs LOST). The agent had to guess."
    },
    {
      "source": "trace",
      "snippet": "Final decision: filter by terminal events ... use any terminal event (3, 4, 5, 6). ... expected count: 902, actual count: 902 ... value diffs: 0 ... Candidate verifier score: 0.0",
      "reason": "The agent oscillated between 'FINISH only (type 4)' and 'any terminal event (3/4/5/6)' and committed to the latter. The verifier rejected the output, strongly indicating the task's '一旦 job 已经 finished' meant FINISH (event type 4) only. The skill gate did not disambiguate 'finished' vs 'terminated'."
    },
    {
      "source": "trace",
      "snippet": "Distinct jobs with FINISH (type 4): 698 ... Intersection (should match output count 644): 644 ... 902 jobs vs 644 vs 1234",
      "reason": "The agent originally produced the strict interpretation (644 jobs via FINISH=4) and then widened the filter to 902. The repair hint explicitly points to '完成事件判定' in Workflow 2, confirming the completion-event criterion itself was wrong."
    },
    {
      "source": "skill",
      "snippet": "a key with the required completion event but no qualifying activity must not be emitted ... compare the output key set as well as aggregate values",
      "reason": "The gate enforces negative-side eligibility (no activity => no output) but does not define a positive-side criterion that distinguishes 'successful completion' from 'any terminal state'. This leaves the agent with no rule when the domain has multiple terminal event types."
    },
    {
      "source": "llm_metadata",
      "snippet": "latency_seconds=22.6081",
      "reason": "LLM diagnosis call completed."
    }
  ],
  "causal_judgment": "The failure is directly caused by Workflow 2's completion-event rule being pitched at too generic an abstraction level: it specifies 'lifecycle/completion event' without instructing the implementer to identify the exact event type that encodes 'finished' for the task domain. For the Google cluster trace, 'finished' means FINISH (eventType=4) only, not any terminal state; the skill's generality let the agent widen the filter to FAIL/KILL/LOST, producing extra output rows that the verifier rejected.",
  "rewrite_targets": [
    "Workflow 2 → 'Semantic Contract Gate for Keyed Event Aggregations': add a mandatory step requiring the implementer to enumerate every terminal/lifecycle event type in the source schema and pick the single predicate that matches the task's completion wording; forbid defaulting to 'any terminal event' when the task says 'finished/completed'.",
    "Non-negotiable Flink Emission Gate: add a sibling 'Completion-Predicate Specification' clause that mandates writing down (a) the exact event-type value(s) that satisfy 'finished', (b) a justification citing the task text, and (c) a counter-example event type that must be excluded.",
    "Remove the broad 'lifecycle event controls when finalization runs' phrasing in favor of 'the completion predicate P_finish must be a single, documented event-type set' to prevent over-generalization."
  ],
  "summary": "Workflow 2's completion-event rule is too generic ('lifecycle event' with no event-type disambiguation), so the agent widened 'finished' from FINISH to all terminal states (FAIL/KILL/LOST), producing 902 rows instead of the FINISH-only expected set and failing the verifier."
}

LLM revision guided by paired-execution diagnosis, retrieved repair principles, anti-overfitting checks, verifier alignment, and utility-based acceptance.