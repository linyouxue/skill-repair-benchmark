Derived from saved JSON. This proposal is not automatically the selected version.

{
  "labels": [
    "wrong_abstraction_level",
    "false_certainty"
  ],
  "evidence": [
    {
      "source": "skill",
      "snippet": "If selecting minimum metric (e.g., \"coldest\" TAL or peak): choose `(min_value, smallest_tc_id)`.",
      "reason": "Skill prescribes picking the TC with the minimum TAL as the representative for Q02, but the location hint flags Q02's representative-TC selection as wrong. The handbook's 'cold spot/worst-case' guidance for TAL likely means the TC at the largest_mass location (coldest physical point), not the TC with the numerically smallest TAL."
    },
    {
      "source": "trace",
      "snippet": "\"run_id\": \"R0001\", \"tc_id\": \"TC3\", \"tal_s\": 129.95",
      "reason": "Agent selected TC3 (smallest TAL) rather than the handbook-indicated representative sensor (e.g., TC at tc_location=='largest_mass'), producing an incorrect tc_id and tal_s for Q02."
    },
    {
      "source": "skill",
      "snippet": "Thermocouple placement: \"cold spot\", \"worst case\", \"representative sensor\"",
      "reason": "Skill lists handbook cues for representative sensor placement but does not operationalize them; instead it falls back to a generic min/max tie-break rule, bypassing handbook-defined location semantics."
    },
    {
      "source": "llm_metadata",
      "snippet": "latency_seconds=12.93",
      "reason": "LLM diagnosis call completed."
    }
  ],
  "causal_judgment": "The skill's Q02 representative-TC rule operates at the wrong abstraction level: it reduces 'representative thermocouple per handbook' to a generic numeric min/tc_id tie-break instead of binding selection to the handbook's physical-location semantics (cold spot / largest_mass). This directive is stated with unconditional certainty, so the executor applied it without consulting tc_location, yielding wrong Q02 tc_id and tal_s values.",
  "rewrite_targets": [
    "Replace the generic 'min TAL + smallest tc_id' rule for TAL representative selection with a handbook-grounded rule: prefer the TC whose tc_location matches the handbook's representative/worst-case placement (e.g., largest_mass / cold spot); only fall back to numeric min + tc_id tie-break if no such location exists.",
    "Convert the sensor-selection section from unconditional directives into if/then rules keyed on handbook location cues, with explicit fallback order.",
    "Add a validation step that logs the chosen tc_location per run so representative-sensor choice is auditable."
  ],
  "summary": "Q02 failed because the skill's representative-TC rule is a wrong-abstraction, over-certain numeric tie-break ('min TAL, smallest tc_id') instead of a handbook-location-based selection (cold spot / largest_mass), causing the executor to pick the wrong tc_id and TAL value."
}

LLM revision guided by paired-execution diagnosis, retrieved repair principles, anti-overfitting checks, verifier alignment, and utility-based acceptance.