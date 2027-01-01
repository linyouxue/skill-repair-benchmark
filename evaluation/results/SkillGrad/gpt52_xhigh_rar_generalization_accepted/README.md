# SkillGrad GPT-5.2 xhigh: reserves-at-risk-calc generalization

**RaR only — five valid training rounds; frozen-S5 three-repetition evaluation is being completed.**
This is a separately accepted train/generalization experiment, not a replacement
for the older MAIN31 RaR result. It does not report completion of Flink, Paper,
or any other task or multi-task project.

Acceptance of the original one-evaluation-per-split batch: **PASS_WITH_DOCUMENTED_LIMITATION**. This does not imply the newly clarified three-repetition evaluation is complete. All eight effective rewards were
traced through native verifier acceptance and consumption. Historical verifier
process exit codes were not independently retained; their exact values remain
**UNVERIFIED**, not assumed zero.

## Task and frozen inputs

Task source: [`reserves-at-risk-calc` at f85d2f796c313cccdf7931bbf8e78de40ab367bf](https://github.com/linyouxue/skill-repair-benchmark/tree/f85d2f796c313cccdf7931bbf8e78de40ab367bf/reserves-at-risk-calc).
The task calculates gold reserves at risk in Excel, with continuous reward
`correct_items / 43` from its unchanged official verifier.

| Split | Countries | Year | Use |
| --- | --- | ---: | --- |
| `train` | Group A, nine countries | 2023 | Diagnosis, Momentum, Patch and Skill inheritance |
| `group_01` | Group B, nine countries | 2023 | Held-out evaluation after freezing S5 |
| `group_02` | Group A, nine countries | 2025 | Held-out evaluation after freezing S5 |
| `group_03` | Group B, nine countries | 2025 | Held-out evaluation after freezing S5 |

The experiment's per-split input identifiers and hashes are retained in the
public acceptance evidence. This result package does not publish Gold/reference
answers or modify benchmark inputs, task code, verifier code, or scoring rules.
Original task inputs are available from the pinned task repository.

## Execution configuration

| Field | Actual configuration |
| --- | --- |
| Method | SkillGrad, native Diagnosis → Momentum → Patch → Skill update → BenchmarkExecutor → Official Verifier |
| Model | GPT-5.2 |
| Client-facing provider | TATU MaaS |
| Deployer route | `AZUREOPENAI-default` |
| Wire model | `gpt-5.2@AZUREOPENAI-default` |
| API | Chat Completions |
| Reasoning effort | `xhigh` |
| Actual BenchFlow | 0.6.7, accepted local adapter/runtime |
| BenchFlow base commit recorded by executor | `aadad44acf27f193df98f438443116d514f51fb8` |
| Protocol | `skillrepair-v1`, version 2; ACP / OpenHands |
| Training limit | At most five valid rounds |
| Agent iteration limit | 60 per original execution, including charged iterations across safe Session continuation |

The `vllm/` prefix in native metadata is the existing adapter alias; the actual
provider is the TATU MaaS route above. This is **not** an independently verified
Azure-native Resource / Deployment. No model, provider, API, effort, or original
method change was introduced for this publication.

## Five valid training rounds

| Round | Skill used | Correct / 43 | Reward | Native termination |
| --- | --- | ---: | ---: | --- |
| 1 | S1 | 23/43 | 0.534883721 | original 60-iteration limit; verifier-only infrastructure recovery |
| 2 | S2 | 17/43 | 0.395348837 | 60-iteration limit |
| 3 | S3 | 27/43 | 0.627906977 | normal end turn |
| 4 | S4 | 16/43 | 0.372093023 | 60-iteration limit |
| 5 | S5 | 43/43 | 1.000000000 | normal end turn |

These are sequential method updates, not five independent statistical trials.
Normally completed low-score rounds count and were not repeated to improve
scores. Infrastructure-interrupted attempts and failed physical requests remain
in the accounting/recovery records; they do not consume a valid training round.

`training/skills/S0` is the preserved initial bundle; `S1`–`S5` are the actual
successive candidates, not regenerated summaries. Native D/M/P tool logs,
manifests, and actual patcher writes are in `training/repair/`. Round 1 reuses
its already completed parent D/M/P; the original retained parent logs are
included separately. No successful D/M/P stages were rerun during Agent recovery.

### Final selection and freeze

The native training procedure retains the final inherited Skill after the
allowed updates; there was no test-based or best-reward reselection. The final
full S5 bundle equals the version actually loaded by training round 5 and all
three tests. It is published byte-for-byte at
[`tasks/reserves-at-risk-calc/repaired_skill/`](tasks/reserves-at-risk-calc/repaired_skill/).

- SkillGrad full-tree SHA-256: `b48a0ffb9e607f62f7d02d5db4608e46ded965ea993d2de1d6d8b1e6ec37c0e8`.
- Native BenchmarkExecutor bundle SHA-256: `00a60156bb5f5bcfa43832ca278aeb464871c7fde15e0c6e26462edf93b4297e`.

These two hash formats serialize paths and file lengths differently. They are
not expected to have the same digest. Per-file SHA-256 values and source/public
hash mappings are provided in `PROVENANCE.json` and `SHA256SUMS`.

## Held-out generalization

| Split | Frozen Skill | Correct / 43 | Reward | Native iterations |
| --- | --- | ---: | ---: | ---: |
| `group_01` | S5 | 27/43 | 0.627906977 | 47/60 |
| `group_02` | S5 | 43/43 | 1.000000000 | 60/60 |
| `group_03` | S5 | 43/43 | 1.000000000 | 50/60 |

Each test used its own inputs, clean initial conversation, Session, workspace,
output, and accounting identity. Test answers and verifier feedback were not fed
back into training or used to select or modify S5. Reaching the Agent limit is
not itself a verifier failure: the official score is retained when valid.

## Automatic recovery and accounting

The explicit gateway handles pre-payload ReadTimeout/connection errors and
retryable provider errors with serialized, bounded backoff. SDK/LiteLLM implicit
retries stay disabled. Each replacement gets a new physical Request ID with a
Logical Request ID, parent / `replacement_of`, body hash and terminal record.
The old local request must terminate and be recorded before its replacement.
Already committed tool events are not replayed; exposed partial completions are
not spliced together with a replacement completion. Safe native checkpoints are
used when stage or Session recovery is needed. No iteration limit was reset.

- This continuation: **461 physical requests**, 437 successes, 18 ReadTimeouts
  and 6 HTTP errors; **24 Usage UNKNOWN** records remain unknown.
- Known usage: **16,086,382 input + 1,139,749 output = 17,226,131 tokens**.
- Preserved parent runs: 51 requests, 1,325,203 known tokens and 5 Usage UNKNOWN.
- Cumulative recorded requests: **512**, with 29 historical/new Usage UNKNOWN.
- Catalog-price estimate for known usage in this continuation: about USD 21.61.
  This is not an authoritative bill; actual total cost and unknown-request fees
  remain UNKNOWN, not zero.

The local context guard and resource protections remained enabled. A captured
model-card context declaration is not presented as an independently measured
maximum upstream context window. No new probes were run for publication.

## Native reward acceptance and documented limitation

For seven regular runs, verifier output → native terminal reward event →
`result.json` → `benchmark_result.json` / trainer reward → final experiment state
was cross-checked. The effective reward is not a hand-entered summary.

Round 1 is explicitly different: its original Agent result still records a
verifier-hardening infrastructure failure and `reward=null`. A separate native
`Rollout.verify()` recovery (`rar-r01-v02`) scored the exact same Agent Excel,
returned 23/43, and the captured native return was consumed by the continuation.
The original failed BenchmarkResult is preserved, not silently rewritten to
success. See `training/runs/round_01/verifier_recovery/`.

The official 43-item CTRF, per-item accuracy, reward and Excel linkage agree for
all eight effective scores. Actual BenchFlow 0.6.7 explicitly accepts a fresh,
valid reward after a nonzero verifier exit; it fails closed for absent/invalid
reward or dependency-install failure. The applicable protocol does not require
an independently persisted process-exit receipt. Exact historical exit codes
remain **UNVERIFIED** and were neither inferred as zero nor reconstructed.

- Historical 39 PASS / 1 UNVERIFIED / 0 FAIL audit:
  [`acceptance/historical_compliance_audit/`](acceptance/historical_compliance_audit/).
- Additive final native-reward acceptance:
  [`FINAL_ACCEPTANCE_DECISION.md`](acceptance/final_reward_acceptance/FINAL_ACCEPTANCE_DECISION.md).
- Final accepted result: **PASS_WITH_DOCUMENTED_LIMITATION**.
- Additive frozen assets:
  [`EXPERIMENT_FREEZE_MANIFEST.json`](acceptance/final_reward_acceptance/EXPERIMENT_FREEZE_MANIFEST.json).

The earlier UNVERIFIED report is preserved with its original finding; the later
decision closes its method-validity gate under the actual reward contract while
retaining the missing-exit-code limitation. Neither publication nor acceptance
reran a model or verifier. Raw VM clock timestamps are preserved and may differ
from the workstation clock; they were not silently rewritten as publication dates.

## Public evidence layout

```text
submission.json
results/                         # machine-readable scores, skills, accounting
tasks/reserves-at-risk-calc/repaired_skill/  # exact complete S5
training/skills/S0 ... S5/        # exact inherited versions
training/repair/                  # D/M/P records and round manifests
training/runs/round_01 ... 05/    # native results, ACP/LLM, CTRF and Excel
generalization/group_01 ... 03/   # isolated native held-out evidence
recovery/                        # request replacement / valid-attempt evidence
acceptance/                      # historical audit and final reward acceptance
PROVENANCE.json                   # original and public SHA-256, transformations
PUBLICATION_SCOPE.json
VALIDATION.json
SHA256SUMS
```

Native ACP, LLM, and standard `results.jsonl` are now available directly in every run directory for the repository artifact validator. Larger trainer and some D/M/P logs remain deterministically gzip-compressed after public-copy sanitization; standard gzip tools restore their complete public transcript. No
Docker images, dependency caches, duplicate checkpoints, secrets, or Gold /
reference evaluator files are included. No single file requires Git LFS.

Skill bundles, Excel outputs, CTRF, item accuracy and scalar verifier outputs are
byte-identical. Other evidence is explicitly a **sanitized public copy**:
credentials/environment fields are removed, and unnecessary local accounts,
absolute host paths, private services and network addresses are replaced with
consistent provenance labels. The original frozen files remain local and
unchanged; their SHA-256 values are retained in `PROVENANCE.json`. The original
freeze manifest's source-file hashes refer to those original bytes, not to the
sanitized public copies. Native model/tool text and scoring are not summarized
away; full raw authenticated HTTP captures and Session storage remain local.

## Offline verification and reproduction boundaries

Run `python verify_publication.py` in this directory to verify all public file
hashes, the exact final Skill tree, score/CTRF/reward/Excel correspondence and
decompression. It uses Python's standard library and performs **no model calls
or verifier execution**.

To perform a new scientific rerun, obtain the pinned task inputs and the native
SkillGrad/BenchmarkExecutor environment, supply your own provider credentials,
and follow the documented training and held-out split isolation. That would be
a separate paid experiment, not part of this archival publication. This package
does not claim that a result archive or a no-model hash check recreates the
original runtime, API availability, hidden upstream deployment, or unknown bills.

## Review correction: three independent frozen-S5 evaluations per split

The five repair updates use different Skills and **are not five repeated train
evaluations**. The final S5 run from training round5 is train repetition1.
The existing group_01/02/03 runs are repetition1 of their respective splits.
Eight additional evaluations are now in progress: train and each test split
repetitions2 and3, all using the same unchanged S5. No D/M/P or new selection is
performed. Missing repetitions are explicitly PENDING, never copied scores.

Task-local repair and evaluation entrypoints/indexes are added at
`reserves-at-risk-calc/result/skillgrad-gpt5.2-xhigh-3repeats/` and
`reserves-at-risk-calc/evaluation/results/methods/skillgrad-gpt5.2-xhigh-3repeats/`.

All eight original native `results.jsonl` files are included, as are the first
training run's independent pre-continuation Session events and parent ACP/LLM
records. The original native artifact validator now reports7/8 healthy, rather
than0/8 missing-format failures. The remaining original round1 record is the
preserved hardening failure; its effective23/43 comes from the separately
documented native verifier-only recovery. It is not relabeled healthy and is
not a frozen-S5 replicate. See `acceptance/ARCHIVE_VALIDATOR_RESULT.json`.

## Review correction: three independent frozen-S5 evaluations per split

The five repair updates use different Skills and **are not five repeated train
evaluations**. The final S5 run from training round5 is train repetition1.
The existing group_01/02/03 runs are repetition1 of their respective splits.
Eight additional evaluations are now in progress: train and each test split
repetitions2 and3, all using the same unchanged S5. No D/M/P or new selection is
performed. Missing repetitions are explicitly PENDING, never copied scores.

Task-local repair and evaluation entrypoints/indexes are added at
`reserves-at-risk-calc/result/skillgrad-gpt5.2-xhigh-3repeats/` and
`reserves-at-risk-calc/evaluation/results/methods/skillgrad-gpt5.2-xhigh-3repeats/`.

All eight original native `results.jsonl` files are included, as are the first
training run's independent pre-continuation Session events and parent ACP/LLM
records. The original native artifact validator now reports7/8 healthy, rather
than0/8 missing-format failures. The remaining original round1 record is the
preserved hardening failure; its effective23/43 comes from the separately
documented native verifier-only recovery. It is not relabeled healthy and is
not a frozen-S5 replicate. See `acceptance/ARCHIVE_VALIDATOR_RESULT.json`.
