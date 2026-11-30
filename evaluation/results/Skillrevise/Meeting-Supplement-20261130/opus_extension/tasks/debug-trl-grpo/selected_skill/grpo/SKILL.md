# debug-trl-grpo

## Purpose
Systematic audit workflow for debugging a TRL GRPOTrainer implementation when reported training shows no improvement. Replaces ad-hoc bug hunting with an exhaustive, checkpointed site-by-site sweep so no known failure class is skipped.

## When to Use
Trigger when the task says a GRPO (or PPO-family RL) training run on a TRL-based codebase fails to improve, and you are permitted to modify the library source but not the user-level training script or reward function. Also use when a prior debug attempt achieved only partial reward on a GRPO rollout benchmark.

## Procedure
- Discover the environment. Locate the TRL source root (e.g. the path given in the task). List the GRPOTrainer file and read every method end to end. Before editing anything, load `references/grpo-trainer-internals.md` and `references/grpo-algorithm.md` and write down the mapping: algorithm step -> method name -> file location. Expected evidence: a table with rows for generate, score, advantage, logprob, loss, update.
- Confirm protected files. Verify that the training script and reward function paths named in the task exist and will not be touched. Expected evidence: `ls` or equivalent output, plus an explicit note "will not modify <paths>".
- Run the full checkpoint sweep below. For every checkpoint, record PASS, FIX-APPLIED, or JUSTIFIED-UNREACHABLE with a one-line reason. Do not proceed to step 4 until every checkpoint has a marker. Checkpoints (audit each named site; these are reusable GRPO/TRL failure classes):
- C1 Log-prob sign and gather. `selective_log_softmax` (or equivalent) must return `logits.gather - logsumexp(logits)`, which is <= 0. Assertion: on a random logits tensor, returned values are all <= 0 and match a reference `log_softmax().gather()`.
- C2 Temperature consistency. The temperature divisor used when recomputing per-token log-probs must equal the temperature used at generation. Assertion: single source of truth for `temperature`; search for every division of logits by temperature in trainer.
- C3 Advantage normalization. `A = (r - mean) / (std + eps)` with `eps` small (1e-4 to 1e-8). Assertion: eps literal is small; grouping is per-prompt, not global; when all rewards in a group are equal, advantages collapse to 0 as intended.
- C4 Completion decode / mask. Decoding and padding-strip must not return empty on valid non-empty completions; completion mask must align 1:1 with the tokens used in logprob computation (no off-by-one from prompt concatenation). Assertion: on a toy batch, decoded strings are non-empty and `completion_mask.sum(-1) > 0`.
- C5 Reference model state. The reference policy must be in `eval()` mode with `requires_grad=False` and no dropout; its logprobs must be computed under `torch.no_grad()`. Assertion: grep for `ref_model` usage and confirm.
- C6 KL term sign and formula. Per-token KL (e.g. k3 estimator `exp(ref-pi) - (ref-pi) - 1`) must be non-negative in expectation and added (not subtracted) to the loss with positive `beta`. Assertion: on identical pi and ref logits, KL is ~0; sign in `loss = -surrogate + beta*KL`.
- C7 Clipped surrogate. `ratio = exp(new_logp - old_logp)`; use `torch.min(ratio*A, clip(ratio, 1-eps, 1+eps)*A)` with the correct sign so loss is `-mean(min_term)`. Assertion: when `new_logp == old_logp`, ratio is 1 and loss gradient reduces to REINFORCE with advantage.
- C8 Loss aggregation and `loss_type` / `scale_rewards` branches. Per-token loss must be masked by completion mask before mean; token-mean vs seq-mean must match the configured `loss_type`. Assertion: masked positions contribute 0; changing `scale_rewards` toggles the documented behavior.
- C9 Reward gather and slicing in `_generate_and_score_completions`. Rewards per completion must index-align with their prompt group; no cross-group leakage in the group mean/std. Assertion: with `num_generations=G`, reshape is `(B, G)` before group stats.
- C10 Cached ref/old logprobs. If logprobs are cached across accumulation steps, cache invalidation must match the generation batch; stale caches produce ratio ~1 and zero learning signal.
- C11 Dtype and device. Loss and advantages computed in fp32 where required; no silent fp16 underflow on `std` or `exp`.
- After every checkpoint has a marker, re-read the sweep table and confirm no checkpoint is left as "unchecked". Then run a short training smoke test (a few steps) and inspect: reward distribution is non-degenerate, KL is finite and small, grad norm is non-zero. Only then declare completion.

## Constraints / Pitfalls
- Stop condition is "every checkpoint marked PASS or JUSTIFIED-UNREACHABLE", not "N plausible bugs found". Finding 2 or 3 bugs is not sufficient grounds to stop.
- Do not modify the files the task declares off-limits (training script, reward function). Confirm their paths before any edit.
- Do not hard-code fixes to specific line numbers; treat each checkpoint as a reusable failure class and apply the minimal source change that restores the invariant.
- Do not invent verifier details not stated in the task; the only acceptance signal is that training improves under the given script and reward.
- Load the trainer-internals reference before editing. Grepping the trainer by hand is not a substitute and historically misses sites like temperature consistency, ref-model grad state, and KL sign.
- Keep edits minimal and local to the failing invariant; avoid refactors that change public API of TRL classes used by the untouched training script.
- All assertions in the sweep should be verifiable on a small synthetic tensor or a short dry-run, not just by reading code.