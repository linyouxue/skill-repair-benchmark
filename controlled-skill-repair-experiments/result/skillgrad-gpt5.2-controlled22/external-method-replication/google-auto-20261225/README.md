# Google Auto: external seven-slot execution submission

This directory preserves the externally supplied Google Auto results archive as received. It is an independent method-replication submission for review, not an update to the accepted frozen Controlled22 result denominator.

## Submitted outcomes

| Slot | Externally reported outcome |
|---|---|
| full-gold-fix-build-google-auto | FAIL |
| condition-single-fix-build-google-auto-all | FAIL |
| condition-single-fix-build-google-auto-RI-001 | FAIL |
| condition-single-fix-build-google-auto-RI-002 | PASS |
| single-fix-build-google-auto-all | FAIL |
| single-fix-build-google-auto-RI-001 | FAIL |
| single-fix-build-google-auto-RI-002 | FAIL |

Original remains paused. `full-gold-data-to-d3` is outside this submission.

## Contents and integrity

- `skillgrad-googleauto-results-20261225.zip`: unchanged contributor archive, 475,664 bytes; includes submitted summary, per-run response/event metadata, patches, candidate Skills, and recovery records.
- `SUBMISSION.json`: archive identity, declared counts, review boundary, and outcome classification.
- `SHA256SUMS`: checksums for the files in this directory except itself.

After extracting the ZIP, verify the 409 file hashes listed in its `sha256.json`. All 409 listed hashes were checked locally and matched. The original archive was also scanned for common credential/private-key patterns; no matches were found. These checks establish transport integrity, not experiment validity.

## Interpretation and evidence boundary

The contributor reports 1 PASS and 6 FAILs. The provider ledger contains 1,121 distinct requests and 56,987,170 known total tokens; 19 non-success terminal records have unknown usage. This subtotal excludes the historical Full Gold Agent requests and independent context probes. Actual fees remain unknown.

The `vllm/gpt-5.2` model alias is also present in the frozen executor configuration. The archive's Agent response summaries identify `aresponses` and, where returned, high reasoning effort. Provider/protocol labels alone do not establish that the method is invalid, nor independently prove the actual upstream model deployment.

The supplied metadata is a reduced export. The underlying execution machine retains the original records. Before treating the reported outcomes as independently verified method-replication results, reviewers should obtain the executed verifier hashes and original CTRF/build logs bound to the final workspace, source/image/input provenance, and (for Repairs) S0, Momentum lineage, stage inputs, and cumulative continuation accounting.

Specific review points include the expanded Diagnosis context guard (Repair ALL has a visible D/M/P input above the intermediate 220k threshold), Repair RI-002's S5 continuation/new-attempt budget, and the Full Gold `diff failed / build passed` scoring details. Candidate Skill tree hashes were independently recomputed using the native algorithm and matched for all 15 exported rounds.

No model requests, new experiment attempts, verifier rescoring, or changes to existing Controlled22 membership, verdicts, or cost ledgers were made to publish this submission. The archive's original outcome claims are preserved; evidence-pending status must not be interpreted as confirmed invalidity or converted into accepted frozen results.
