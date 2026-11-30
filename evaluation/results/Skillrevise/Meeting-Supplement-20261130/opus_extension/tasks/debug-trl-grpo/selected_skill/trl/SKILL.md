# trl-grpo-bug-audit

## Purpose
Reusable audit workflow for finding and fixing bugs in a local TRL source tree used for GRPO training. Treats upstream TRL as the ground-truth contract and GRPO math invariants as the checklist, so audits are provably complete rather than ad hoc.

## When to Use
Trigger: user reports that GRPO (or similar RL) training on a local TRL checkout shows no improvement and asks for bug fixes in `trl/` while training script and reward function are off-limits. For feature or refactor work, use the plain TRL reference instead; this skill is debug-only.

## Procedure
- Discover: `git -C <trl_dir> status`, `git log -1`, and `git remote -v`. Identify the upstream commit. If no git history, fetch a known-good TRL version into a sibling dir for diffing. List every file under `<trl_dir>/trainer/` touching GRPO, utils, and the ref model.
- Validate (invariant checklist, one assertion each, record PASS/FAIL before editing):
- Per-token log-prob sign: `selective_log_softmax` output <= 0 and matches `F.log_softmax(...).gather(...)` within tol.
- Advantage normalization: epsilon is small (~1e-4 to 1e-8), added to std not mean; grouping/`repeat_interleave` matches `num_generations`.
- Temperature consistency: sampling temperature equals the temperature used when recomputing log-probs.
- KL estimator (k3): non-negative and uses `ref_logp - logp` in the correct direction.
- Clip surrogate: ratio = exp(logp - old_logp); min of unclipped and clipped; sign of loss is negative of objective.
- Reward/group shapes: rewards reshaped to `[B, G]` before mean/std; broadcast back correctly.
- Reference model: `eval()`, `torch.no_grad()`, dropout off, no grad accumulation.
- Decode contract: do NOT infer behavior; `git diff` `decode_and_strip_padding` against upstream. Edit only hunks that differ from upstream AND fail an invariant above.
- Act: fix only invariants that FAIL. For each fix, cite the diff hunk and the failed assertion. Never edit `/app/train_grpo.py` or `/app/reward_fn.py`.
- Verify + Recover: re-run the checklist; run the training script briefly and confirm loss/reward trend. If the verifier returns partial credit or any invariant is ambiguous, re-diff every modified file against upstream and re-run step 2 before declaring done.

## Constraints / Pitfalls
- No edit without a diff hunk AND a failed invariant assertion; inference alone is insufficient (this is the C4 trap).
- Forbidden files: `/app/train_grpo.py`, `/app/reward_fn.py`. Flag issues there in the report instead of patching.
- Do not rewrite utilities like `decode_and_strip_padding` based on intuition about reasoning markers; upstream behavior is the contract.
- Partial verifier signal is not success: treat it as a trigger to re-audit, not to end the turn.
- Keep the checklist exhaustive; "all other invariants look clean" without recorded assertions counts as FAIL for completeness.