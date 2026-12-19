# Diagnosis Report: skillopt / suricata-custom-exfil

## 1. 诊断修复前轨迹
- baseline_result: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/baseline/original-skill/suricata-custom-exfil/benchmark_result.json`
- baseline comparable/pass: `True` / `False`
- baseline error category: `None`
- rollout_dir: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/jobs/baseline-original-skill/suricata-custom-exfil-opus47-original-skill-r002`

## 2. 诊断定位的 skill，以及如何修复
- overall diagnosis: Across all three samples, the agent produced a Suricata rule whose PCREs matched `blob=` and `sig=` as substrings anywhere in the HTTP request body rather than as actual URL-encoded form parameter names. The negative case `gen_neg_blob_in_value` embeds `blob=` inside another parameter's value (e.g., `note=blob=...&sig=...`) and triggers a false positive. The task-specific scaffold lives in suricata-rules-basics/SKILL.md and must be updated to explicitly teach parameter-boundary anchoring (`(^|&)` ... `(&|$)`) and to enforce exact-length fields via trailing boundaries, not just negative lookahead. Secondarily, the suricata-offline-evejson feedback loop should encourage fabricating adversarial negative pcaps beyond the provided train pcaps.
- diff: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/methods/skillopt/suricata-custom-exfil/diff.patch`
- `pcap-triage-tshark/SKILL.md` diagnosed=False confidence=n/a
  - diagnosis: 
  - repair: 
  - change_summary: []
  - diff_stats: {'added_lines': 0, 'removed_lines': 0}
- `suricata-offline-evejson/SKILL.md` diagnosed=True confidence=0.4
  - diagnosis: The 'Tight feedback loop' section only recommends testing against the provided train_pos/train_neg pcaps. Agents declare success once both pass, but hidden verifiers include additional adversarial negatives (e.g., parameter-name-as-substring attacks) not represented in the training pcaps.
  - repair: Expand the 'Tight feedback loop' section to recommend fabricating additional adversarial negative HTTP request pcaps before declaring success. Suggest using scapy or a simple Python/`printf | nc`-style builder to cover: substring-in-value attacks on form parameter names, off-by-one length boundaries for fixed-length fields, trailing-path variants, and case/header-value variations. Recommend looping Suricata over all of these and confirming zero alerts on each negative before concluding the rule is complete.
  - change_summary: ['insert_after:applied_insert_after']
  - diff_stats: {'added_lines': 46, 'removed_lines': 0}
- `suricata-rules-basics/SKILL.md` diagnosed=True confidence=0.9
  - diagnosis: The 'Task template: Custom telemetry exfil' scaffold does not warn that `blob=` and `sig=` must be matched as URL-encoded form parameter *names*, anchored at the start of the body or immediately after `&`. Without this guidance, agents write PCREs like `/blob=[A-Za-z0-9+\/]{80,}/P` that match substrings inside other parameter values (e.g., `note=blob=...`), causing a false positive on the `gen_neg_blob_in_value` negative case. The scaffold also doesn't explain that 'exactly 64 hex chars' for `sig` must be enforced with a trailing boundary (`&` or end-of-body), not merely a negative lookahead.
  - repair: Update the 'Task template: Custom telemetry exfil' section to explicitly cover URL-encoded form body parsing pitfalls: (1) Anchor `blob=` and `sig=` as parameter names using `(^|&)` and terminate with `(&|$)`, e.g. `pcre:"/(^|&)blob=[A-Za-z0-9+\/=]{80,}(&|$)/P"` and `pcre:"/(^|&)sig=[0-9a-fA-F]{64}(&|$)/P"`. (2) Call out the specific false-positive pattern `note=blob=<base64>&sig=<hex>` as a case that must NOT alert. (3) Note that fixed-length fields like a 64-hex `sig` should be bounded by `&` or end-of-body rather than relying solely on a negative lookahead. (4) Add a short checklist of negative self-tests: `blob=` as substring of another value, `sig=` with 63/65 hex chars, trailing path variants like `/telemetry/v2/report/extra`, and wrong header values. Keep the scaffold a scaffold — do not provide the full working rule.
  - change_summary: ['replace:applied_replace', 'replace:applied_replace', 'replace:applied_replace']
  - diff_stats: {'added_lines': 26, 'removed_lines': 10}

## 3. 是否修复成功及原因
- comparable/pass: `True` / `True`
- skill_exposure_verified: `True`
- outcome_category: `repair_success`
- analysis: The method-skill run is comparable and passed the task verifier.

## 4. 修复时间及成本开销
- optimizer total tokens: `7444`
- optimizer duration sec: `13.571`
- baseline evaluation: `{'wall_time_sec': 241.5, 'cost_usd': None, 'provider_requests': 21, 'agent_iterations': 21, 'termination_reason': 'end_turn'}`
- method evaluation: `{'wall_time_sec': 1633.4, 'cost_usd': 1.01143975, 'provider_requests': 29, 'agent_iterations': 29, 'termination_reason': 'end_turn'}`
- known_total_cost_usd: `1.01143975`
