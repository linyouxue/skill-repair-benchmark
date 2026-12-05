# SkillGrad GPT-5.2 Controlled22

This package reports frozen SkillGrad results from the October 20, 2026 Controlled Skill Repair release. Task-specific skills were repaired with a Diagnoser, Momentum, and Patcher sequence, then evaluated with the official task verifier in the BenchmarkExecutor. Original, Full Gold and damaged-condition Controls measure the corresponding native execution baselines.

## Coverage and outcomes

| Lane | Slots | Valid | Pass | Fail | Evaluator invalid | Not run |
|---|---:|---:|---:|---:|---:|---:|
| Control | 33 | 27 | 7 | 20 | 1 | 5 |
| Repair | 22 | 19 | 12 | 7 | 0 | 3 |

There were 28 attempted Control slots. The final membership includes Full Gold Dialogue Parser Attempt 002 and excludes Full Gold Data-to-D3 Attempt 003 as evaluator-invalid. Earlier infrastructure-invalid attempts remain in the private archive and have no effect on effective counts. Five accepted Original controls reuse matching native qualification rollouts. Original Flink uses its separate formal Control.

Repair PASS is a native verifier result. Some repaired Skills made no native gain or had unresolved semantic limitations in the organizer review. The 12 passes do not establish 12 complete semantic repairs. All seven S5 failures remain in the final results.

| Lane | Condition | Outcome | Count |
|---|---|---|---:|
| CONTROL | all_faults | NOT_RUN | 1 |
| CONTROL | all_faults | valid_fail | 4 |
| CONTROL | full_gold | EVALUATOR_INVALID | 1 |
| CONTROL | full_gold | NOT_RUN | 1 |
| CONTROL | full_gold | valid_fail | 3 |
| CONTROL | full_gold | valid_pass | 3 |
| CONTROL | leave_one_out | NOT_RUN | 2 |
| CONTROL | leave_one_out | valid_fail | 7 |
| CONTROL | leave_one_out | valid_pass | 3 |
| CONTROL | original | NOT_RUN | 1 |
| CONTROL | original | valid_fail | 6 |
| CONTROL | original | valid_pass | 1 |
| REPAIR | all_faults | FINALIZED_PASS | 2 |
| REPAIR | all_faults | FINALIZED_S5_FAIL | 2 |
| REPAIR | all_faults | NOT_RUN | 1 |
| REPAIR | leave_one_out | FINALIZED_PASS | 7 |
| REPAIR | leave_one_out | FINALIZED_S5_FAIL | 3 |
| REPAIR | leave_one_out | NOT_RUN | 2 |
| REPAIR | location_hint | FINALIZED_PASS | 3 |
| REPAIR | location_hint | FINALIZED_S5_FAIL | 2 |

| Candidate stage | Verdict | Count |
|---|---|---:|
| S1 | valid_fail | 10 |
| S1 | valid_pass | 9 |
| S2 | valid_fail | 8 |
| S2 | valid_pass | 2 |
| S3 | valid_fail | 7 |
| S3 | valid_pass | 1 |
| S4 | valid_fail | 7 |
| S5 | valid_fail | 7 |

## Frozen runtime and lineage

D/M/P used the TATU GPT-5.2 route. Native execution used vllm/gpt-5.2, OpenHands CLI 2df8a2835d3f1bd2f2eadf5a7a2e1ad0dfb0d271 and OpenHands SDK/tools 1.28.1. The root Agent budget was 60 iterations, with at most five valid Repair rounds. The release specifies BenchFlow 0.6.5-format tasks. The recovered executor uses BenchFlow 0.6.7 at aadad44acf27f193df98f438443116d514f51fb8 for required APIs, with original native qualification and frozen transport adaptations. Binary equivalence across the two versions is unproven. Per-rollout versions are recorded in native summaries.

All 51 candidate, handoff and effective Skill trees matched. All 51 Momentum input/output hashes and observed M-stage input reads matched. All 19 M0 records match the frozen empty initialization. Every later round inherits the prior output from the same Trial. Full historical per-stage permission enforcement and provider context remain incomplete.

Controlled22 D0 had the official task export, condition guidance and the complete original Skill for that condition. The historical MAIN31 D0 used an S0 execution trajectory. Subsequent Controlled22 D stages consumed approved sanitized feedback from the immediately prior rollout.

## Evidence Boundary and incidents

The final targeted audit reviewed all 211 successful historical reads across six Trials, resolved 22 of 22 uncertain associations, and verified that all four denied requests returned only containment errors. No successful forbidden file read was confirmed. Those six Trials carry NO_CONFIRMED_BOUNDARY_BREACH_WITH_AUDIT_LIMITATION. The historical ToolContext and full provider envelopes were not recovered.

SEC RI-003 retains its first valid Native PASS, S1 Attempt 002, reward 1.0. The organizer independently records a historical operator-scope incident on that attempt. The November 22, 2026 organizer-side credential-handling incident is independently disclosed. No credential values are included.

## Cost and unrun slots

The experiment ledger reconciles to USD 62.62730125 in known charges. It includes USD 43.03410125 of Executor ledger charges, USD 19.5724 of listed D/M/P charges at console precision, and USD 0.0208 in a historical unattributed carry-forward. Thirty unpriced Executor requests are counted in the ledger, with two additional unpriced rollout records lacking request counts. One D/M/P cycle has an unknown cost. Unknown values are excluded from the known subtotal.

All eight unrun slots belong to Google Auto. They comprise five Controls and three Repairs. Their IDs are listed in SLOT_STATUS.csv. They remain out of the valid-result denominator.

## Reproduction and public evidence

1. Obtain the October 20, 2026 Controlled Skill Repair release and check the release SHA in EXPERIMENT_CONFIG.json. Select the exact condition and slot in SLOT_STATUS.csv.
2. Recover the frozen SkillGrad and BenchmarkExecutor versions, use the per-rollout runtime versions and recorded pinned environments, and preserve the official task and verifier. Reproduce with authorized provider credentials and the stated iteration limits. A new execution is a separate experiment.
3. For a Repair verification-only replay, start from the recorded candidate Skill and check the candidate, handoff and effective tree hashes using CANONICAL_AUDIT_FINAL.csv. Preserve the D/M/P evidence boundary if repeating the repair workflow.
4. Verify the public package with sha256sum -c SHA256SUMS. PUBLICATION_SOURCE_MANIFEST.json maps each derived public artifact to source SHA-256. Source paths are relative identifiers in the private evidence tree. Source material and placement needed for exact audit replay remain available to the organizers.

Canonical rollout artifacts subdirectories had no files available for byte-for-byte public export.

This result publication preserves aggregate verifier evidence, sanitized request metadata, usage aggregates and source hashes. Private storage retains raw ACP and LLM traces, complete request envelopes where captured, original task and hidden verifier materials, native sessions, caches, and installer logs. No experiment was rerun for this publication.

Public Skill copies include 81 files with redacted example contacts or credential-like literals, or whitespace normalized for Git. The source manifest records each change and original hash. Verify frozen tree digests from the organizer copies for these bundles. Local service names and loopback examples in reference code describe the task environment.
