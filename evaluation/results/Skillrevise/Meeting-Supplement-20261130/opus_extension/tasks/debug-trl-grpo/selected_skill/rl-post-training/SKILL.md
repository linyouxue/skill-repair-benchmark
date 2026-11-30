# rl-post-training

## Purpose
Diagnostic workflow for debugging RL-based language-model post-training (GRPO, PPO, REINFORCE, DPO) when training shows no improvement, reward stagnation, loss anomalies, or NaN gradients. Enforces a per-stage checkpointed search across the full reward -> advantage -> log-prob -> loss -> generation pipeline, and a mandatory end-to-end verifier gate before declaring completion.

## When to Use
Use when an RL fine-tuning run (any policy-gradient or preference-optimization variant) produces no learning signal, flat loss, degenerate rewards, or verifier scores below target, and you must locate and fix bugs in the trainer or surrounding pipeline. Applies to tasks where a training script and reward function are off-limits and the bugs live in the underlying library or data path.

## Procedure
- ### Checkpoint 0: Discover and ground
- Identify which files you may edit and which are off-limits (read the task instruction). Record the forbidden paths.
- Locate the training entry point, trainer class, reward function, and generation path. Note file:line of each.
- Confirm the end-to-end verifier or diagnostic script exists; if missing, note the fallback (manual invariants only). ### Checkpoint 1 through 5: Stage ledger (all five must be filled) Maintain a ledger with one entry per stage. Each entry must contain either (a) a concrete fix (file:line + before/after) or (b) a no-bug justification citing a specific invariant assertion that passed. A stage is not "done" until its entry is non-empty and evidence-backed. Stage 1 - Reward signal
- Assert rewards are non-constant across a batch: `assert rewards.std() > 0` on a sample batch.
- Decode and print several completions alongside their rewards; confirm correlation by inspection.
- Confirm the reward function sees the text the model actually produced (post-decode, post-strip). Stage 2 - Advantage computation
- Assert `advantages.abs().max() > 0` when rewards vary.
- Check group size G: if `G <= 2`, std is undefined or unstable; flag as a bug candidate.
- Check magnitude/dtype of epsilons and clip bounds in the advantage path against what the math requires. Stage 3 - Log-probability computation
- Assert `(log_probs <= 1e-6).all()` for valid tokens.
- Assert `torch.allclose(manual_logprob, F.log_softmax(logits, -1).gather(-1, ids))` on a small deterministic input.
- On near-one-hot logits, assert the dominant token log-prob is close to 0. Stage 4 - Loss, KL, reference model, clipping (executable, not inspection-only)
- Assert loss changes across steps (log at least 3 consecutive step losses; `len(set(losses)) > 1`).
- Assert `kl >= 0` within numerical tolerance.
- Assert reference model is frozen: `all(not p.requires_grad for p in ref_model.parameters())`.
- Assert reference model forward is under `torch.no_grad()` or produces detached tensors.
- Assert clip fraction is in (0, 1) exclusive; near 0 or near 1 is a bug candidate.
- Log policy-gradient term and KL term magnitudes separately; neither should dominate by many orders of magnitude.
- Verify no `.item()`, `.detach()`, numpy round-trip, or in-place op breaks gradient flow in the loss path. Stage 5 - Generation and decoding
- Round-trip representative completion shapes (empty, only-prefix, only-suffix, no formatting markers) through the decode/strip path; assert non-empty output where a human expects non-empty.
- Assert pad and EOS handling matches tokenizer special tokens; print `tokenizer.pad_token_id`, `eos_token_id`, and generation config.
- Print and inspect the exact strings handed to the reward function for a sample batch. ### Checkpoint 6: Mandatory end-to-end verifier gate
- Run the provided end-to-end diagnostic (e.g., `scripts/verify_pipeline.py`) if available.
- Inspect every line marked `?` or flagged as anomalous; resolve each by either a code fix or an invariant-backed justification.
- Do not declare completion until the script runs to completion with no unresolved `?` lines, or, if no script exists, until all five stage ledger entries are filled and every invariant in the table below passes. ### Checkpoint 7: Fix-don't-rewrite discipline
- A bug in a branched function is a bug in one branch. Before editing, enumerate input shapes and branch outputs, identify which violate the contract, and change only those.
- Replace a wrong constant with a correct constant; do not delete surrounding numerical-stability logic.
- Re-run Checkpoint 6 after every edit. ## Invariants Table | Invariant | Check | |-----------|-------| | `log_prob <= 0` | `assert (log_probs <= 1e-6).all()` | | Manual log-prob matches reference | `torch.allclose(manual, F.log_softmax(...).gather(...))` | | `sum(softmax(logits)) == 1` | `torch.allclose(softmax.sum(-1), ones)` | | `0 < epsilon << 1` | `assert 0 < epsilon < 1` | | Advantages non-zero when rewards vary | `assert advantages.abs().max() > 0` | | `kl >= 0` | `assert kl.min() >= -1e-5` | | Reference model frozen | `all(not p.requires_grad for p in ref.parameters())` | | Loss changes across steps | `len(set(step_losses[:3])) > 1` | | Clip fraction in (0, 1) | `0 < clip_frac < 1` | | Decode round-trip preserves content | Non-empty output for all representative shapes |

## Constraints / Pitfalls
- Do not modify files the task declared off-limits (e.g., training script, reward function). Confirm the forbidden list before editing.
- Do not declare completion until all five stage ledger entries are filled with fix-or-justification AND the end-to-end verifier (if present) runs cleanly. Finding "three bugs" is not a stopping condition.
- If fewer than five stages have produced a fix or an invariant-backed no-bug justification, continue searching; premature termination is the dominant failure mode of this task family.
- Fallback when the end-to-end verifier script is missing or broken: execute every row of the invariants table manually on a sample batch and record pass/fail in the stage ledger before declaring done.
- Do not collapse a multi-branch helper (decode, strip, mask) to a one-liner without re-reading its call sites; other callers rely on the branches.
- Do not paste hidden-verifier answers or hard-coded expected outputs into fixes; fix the contract, not the instance.
- Detailed pitfall catalog lives in `references/common-pitfalls.md`; load it when a suspicious area needs pattern-matching against known shapes.