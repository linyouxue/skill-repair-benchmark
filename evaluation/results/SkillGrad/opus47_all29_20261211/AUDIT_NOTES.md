# Audit notes and evidence limitations

The accepted specialized audit is CONDITIONAL_PASS, not an unconditional complete audit PASS.

1. For the 14 new tasks, all 43 canonical rounds have verified Momentum inputs/inheritance, Patcher inputs/writes, full Skill bundle lineage, and Formal Executor bundle handoff.
2. All 43 Diagnosis stages were configured with correct, hash-matched Skill input paths and complete staged bundles. Only five rounds have explicit successful Skill-body read evidence. Actual body delivery/consumption in the other 38 rounds cannot be fully confirmed from the available initial context records; this is an evidence gap, not a confirmed violation.
3. Thirty-nine rounds have evidence of reading the entire normalized trace file. Travel S2–S5 have correct predecessor bindings but incomplete evidence that the full trace reached Diagnosis. Files were staged correctly; absent read logs do not establish either delivery or non-delivery.
4. Normalization is not lossless raw ACP input: long text/content_text fields are capped at 12,000 characters with an explicit truncation marker, and output inventory excerpts at 2,000 characters. The 43 rounds contain 198 marked fields. The raw canonical ACP evidence published here is not truncated; generated timelines are readable exports with the official script's documented preview and agent_thought omission policy.
5. No actual forbidden read was found in recorded canonical D/M/P accesses. One expected-path read returned File not found. Complete system-wide access observability is not claimed.
6. TicToc's premature old S2 branch was isolated after its predecessor S1 verifier-startup failure was recognized. The final S2 uses the recovered, valid S1 and newly generated D/M/P products. Legitimate S1 frozen Skill/Momentum created before the erroneous advancement were retained for same-round recovery; erroneous S2 products were not inherited.
7. Provider actual monetary charges/currency were unavailable. Two early infrastructure-invalid requests lack final receipts; their usage/cost remains unknown. Unknown cost is not zero cost and is not, by itself, evidence that a final result is invalid.
8. The 14 new tasks reused the group's published historical Opus Original-Skill baseline via OpenRouter. New repair calls use Tatu Opus 4.7. Requested routes, provider-reported model fields and observability limits are preserved; no claim about a provider's internal deployed snapshot is added.
9. Historical run metadata is unchanged except recorded credential redaction in publication copies. In particular the previously published Seismic original_run identifies GPT-5.2; the additional Opus reference does not overwrite or relabel it.
10. The current stock executor-results reader filters exact method_id. New raw executor namespaces differ from the retained publication method name. The explicit task/run mapping is in experiment_manifest.json and evidence_index.json; no automatic evaluator import or semantic scoring of all 29 tasks is claimed.

## Available and missing raw evidence

All 29 task pairs include executor_request.json, result.json, benchmark_result.json and nonempty raw canonical ACP JSONL. Complete final Skill bundles are present for all 29 tasks.

LLM trajectories and original BenchFlow training-row sources are included as lossless gzip wherever available. Sixteen historical runs (the 15 old repaired runs and the published Seismic original run) have no available LLM/training-row originals in the trusted publication sources. These are listed separately in evidence_index.json. Nothing was reconstructed, fabricated or replaced with another run.

The sealed local archive retains the 43-round intermediate chains and infrastructure-invalid attempts. Only canonical before/after runs are counted in this publication; excluded branches are not added to the timeline total.

## Integrity and credentials

Only publication copies may have credential-bearing local proxy URL tokens redacted; the independent redaction log records source and destination hashes. No terminal status, model route, run ID, Diagnosis text or Skill content was changed to pass validation. Original sealed assets and historical publication directories remain unchanged.

## Inherited documentation links

Four relative links are unresolved in the unchanged historical final Skill bundles: three Flink links to sibling engineering-team Skills outside its frozen bundle, and Seismic's singular obspy-client-fdsn.md spelling versus the existing obspy-clients-fdsn.md file. They are enumerated in VALIDATION.json. No Skill file was edited or invented to repair these inherited references; all authored publication/index links resolve.
