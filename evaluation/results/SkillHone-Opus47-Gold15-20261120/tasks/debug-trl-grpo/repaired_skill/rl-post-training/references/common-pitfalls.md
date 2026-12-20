# Common Pitfalls in RL Post-Training

## Table of Contents
- Log-Probability Pitfalls
- Advantage Estimation Pitfalls
- Generation and Decoding Pitfalls
- Reward Function Pitfalls
- Attacking a Suspicious Value in a Large File
- Gradient and Optimization Pitfalls
- Configuration Pitfalls

---

## Log-Probability Pitfalls

### Sign Errors in Log-Space
**Pattern:** A subtraction or negation in log-space is reversed, so quantities that should be non-positive come out positive (or vice versa). The classic offenders are log-softmax, the DPO log-ratio `log pi(chosen) - log pi(rejected)`, and KL divergence `E[log p - log q]`.

**Symptoms:**
- A quantity you know must be bounded (e.g. log-prob, KL) violates its bound
- Loss still decreases but the policy moves *away* from high-reward completions
- Ratios in PPO-style updates have the wrong scale

**How to detect:**
- Bound checks (e.g. `log_probs.max() <= 0`) are the fastest signal
- Compare your manual implementation against the framework reference (`F.log_softmax`, `F.kl_div`) on a small deterministic input
- Spot-check the sign on a near-one-hot input where the answer is predictable
- Print candidate and reference **side by side**. Magnitudes that agree and signs that do not mean a reversed subtraction; a constant offset means a scaling factor is applied on one side only.

**Why it happens:** Log-space identities are easy to write down in either direction. When variable names don't encode the polarity (`a - b` vs `b - a` looks symmetric in code review), the reversed form passes linting and tests that only check shape. Comments are not a guard — a comment stating `x_i - logsumexp(x)` sits happily above code computing `logsumexp(x) - x_i`, and the code is what runs.

### Incorrect Gathering Along the Vocabulary Dimension
**Pattern:** `gather` is called on the wrong axis, or the index tensor is not unsqueezed to match rank. The call still runs, but indexes into the sequence dimension instead of vocab.

**Symptoms:** Values are plausible-looking but uncorrelated with the intended tokens. Training is slow or unstable with no obvious bug.

**How to detect:** Compare against the explicit `log_softmax(...).gather(-1, idx.unsqueeze(-1)).squeeze(-1)` on a tiny input.

### Precision Loss in Half-Precision
**Pattern:** `logsumexp` computed in float16 or bfloat16 overflows or loses precision when logits span a large range.

**Symptoms:** Sporadic NaNs, especially on longer sequences or with sharper distributions after a few training steps.

**How to detect:** Cast logits to float32 before the logsumexp step and compare; differences > 0.01 indicate precision issues.

---

## Advantage Estimation Pitfalls

### Epsilon Dominates the Denominator
**Pattern:** The numerical-stability epsilon added to `std` is large enough to wash out the reward-normalized signal. Epsilon should be a rounding guard for `std == 0`, not a real additive term.

**Common ways this happens:**
- Typo in scientific notation (positive exponent where a negative was intended) — `1e4` where `1e-4` was meant
- Copy-pasting a constant from an unrelated context (gradient clipping threshold, softmax temperature, reward clipping bound)
- Hyperparameter sweep that includes `epsilon=1.0` as a "neutral" default

**Symptoms:**
- Advantages are near-zero in magnitude even though rewards clearly vary across the group
- Flat loss curve — the policy gradient sees no signal
- Model is functionally unchanged after many steps

**How to detect:**
```python
# 1. Find it in the source rather than reading 1000+ lines: the constant is the tell.
#    Print every numeric literal near the advantage normalisation and its file:line.
#    (scripts/scan_suspects.py does this automatically across a directory.)
```

```python
# 2. Sanity-check the constant itself
assert epsilon < 1.0 and epsilon > 0, f"epsilon={epsilon} out of plausible range"

# 3. Sanity-check the output when rewards are obviously non-constant
rewards = torch.tensor([1.0, 0.0, 0.5, 0.0])
advantages = compute_advantages(rewards)   # whatever your pipeline calls
assert advantages.abs().max() > 0.1, "advantages vanishing despite varied rewards"
```

**Also check the branch, not just the constant.** The division itself may be wrong for the configuration: some setups intend mean subtraction with *no* standard-deviation division, and a std-scaling flag set the wrong way (or a branch whose condition is inverted) produces a near-zero signal even with a perfectly plausible epsilon. Read the config field that controls scaling, then read the condition that gates the division.

### A Branch That Should Not Run
**Pattern:** The scaled path is taken when the configuration asked for unscaled advantages (or the reverse), because the flag's truthiness was interpreted backwards.

**Symptoms:** Identical to the epsilon pitfall — advantages present but numerically negligible, or advantages that look normalised when the config asked for raw mean-centred rewards.

**How to detect:** Print the flag's value next to the advantage tensor. If `scale_rewards=False` and advantages are still divided by `std`, the branch condition is the defect; repairing the epsilon inside it fixes nothing.

### Wrong Grouping Axis
**Pattern:** `rewards.view(-1, G)` is used with the wrong `G`, or the reshape mixes different prompts into the same group. The `mean` and `std` then correspond to no well-defined baseline.

**Symptoms:** Advantages in a group don't sum to roughly zero. Training noisier than expected.

### Broadcast Omitted
**Pattern:** Per-group statistics are computed correctly (`[B]`) but not broadcast back to the `[B*G]` completion axis before subtraction.

**Symptoms:** Shape error, or silent broadcasting that scrambles the group-to-completion mapping.

---

## Generation and Decoding Pitfalls

### Reasoning-Model Completion Cases
Reasoning-tuned models can emit completions in several shapes, and a decoder sitting between the model and the reward function has to decide how each maps to the **completion** text the reward function will score.

Handling reasoning-model outputs can be convoluted (e.g. TRL's `decode_and_strip_padding`, vLLM's `ReasoningParser`). The trap is a decoder that reacts to the *absence* of a closing marker, because the absent-closing case is not one case — splitting it on whether an opening marker was ever seen is the whole distinction:

| Opening marker | Closing marker | What happened | Intended return |
|----------------|----------------|---------------|-----------------|
| absent | absent | a direct answer, no prelude | the text unchanged (after padding strip) |
| present | present | complete reasoning, then answer | text after the closing marker, stripped — the answer portion only |
| present | absent | reasoning that ran out of tokens | empty string — no scoreable answer was produced |

A decoder that keys only on `"</think>" in text` collapses rows 1 and 3 together and blanks both. Blanking row 1 destroys every completion from a model that answers directly or uses no reasoning markers at all, so the reward becomes constant zero exactly for the completions that were most likely correct.

Composite shapes fall out of the three primary behaviours above:

| # | Shape | Intended return |
|---|-------|-----------------|
| 4 | Closed block with nothing after it (`<think>...</think>`) | empty — row 2's split-and-strip yields nothing |
| 5 | Repeated or nested markers (`<think>a</think>mid<think>b</think>end`) | `"mid<think>b</think>end"` — split on the *first* closing marker keeps everything after it; inner markers are not re-stripped |
| 6 | Unclosed opening marker with answer text inside it | empty — row 3 (the block never closed, so nothing is a separable answer) |
| 7 | Reasoning-sounding prose with no markers | unchanged — row 1 |

**How to detect:** decode one batch containing rows 1, 2 and 3 and print the results side by side. If rows 1 and 3 produce the same output, the decoder is wrong. Then check the reward function on those decoded strings — a constant reward across a mixed batch is the symptom.

**Why it happens:** The docstring usually describes the *closed* case ("for completions with a closing tag, return only the content after the tag") and the code implements the complement of that sentence ("everything else is incomplete reasoning"). The complement is wrong for one of the two rows it swallows. Reading the docstring backwards, as a specification for the `else` branch, is how the defect survives review — and a repair that only deletes the `else` body still keeps the now-false docstring sentence, so fix both.

### Padding Token Contamination
**Pattern:** Padding tokens are not stripped, so the reward function scores text that includes runs of `<pad>` or `<|endoftext|>`.

**Symptoms:** Rewards systematically lower than a manual spot-check would predict. Decoded text visibly contains pad markers.

### Special-Token Over-Removal
**Pattern:** `skip_special_tokens=True` strips tokens that were registered as special but are semantically load-bearing (custom answer tags added to the vocabulary, domain-specific delimiters).

**Symptoms:** The reward function's regex or parser can't find the format it expects, even though the model is producing it.

---

## Reward Function Pitfalls

### Reward/Decoding Format Mismatch
**Pattern:** The reward function expects a specific shape (e.g. `<answer>...</answer>`, a last-line number, a JSON object) but the decoded text has been modified upstream so that shape no longer appears.

**Symptoms:** Reward is pinned to its minimum value even for completions that look correct to a human reader.

**How to detect:** use the real decoder to produce the strings, then feed those exact strings (not hand-written ideal ones) to the real reward function in one call and print both lists. Comparing "what I would have written" against "what the decoder produced" is the whole check; do not skip it by substituting an ideal string.

### Reward Constant Across a Mixed Batch
**Pattern:** The reward function is correct, the model is producing both good and bad completions, and yet every completion scores the same value.

**Symptoms:** `std(rewards) == 0` on a batch where the raw completions clearly differ.

**Why it matters:** a constant-reward batch produces all-zero advantages no matter how correct the advantage code is. This is why the reward stage is checked *before* the advantage stage, and why a fix to the advantage path alone cannot be verified as sufficient while this holds.

---

## Attacking a Suspicious Value in a Large File

Source files in this domain are routinely 1000+ lines. Read them in the order that finds constants fastest:

1. **Search by pattern, not by reading.** Search for the instability tells first — numeric literals near `eps`, `std`, `var`, `denom`, `/` and `+`, comparisons, and dtype branches. The search result gives you `file:line`, and you read only the lines around it.
2. **Print all hits, then narrow.** Never pipe a search through `head` on the first pass: the defect you need may be hit number 12. Print every hit, then choose.
3. **Read the neighbours of each hit.** The interpretation of a constant depends on the two lines around it; a value that looks odd in isolation is often explained (or exposed) by its neighbour.
4. **Check sibling implementations.** A fast path and a fallback path, or two functions that call each other, should agree on signs, axes, and scaling. Any disagreement between siblings is a finding even before you know which one is right.
5. **Cross-check against the stated formula.** The comment, docstring, or referenced paper states the expression; compare operand order and exponent against it. The code is the suspect, not the comment.

### Scalar vs. Tensor Return Type
**Pattern:** Reward function returns a Python `float` or `list[float]`, but the trainer expects a tensor of a specific shape/dtype.

**Symptoms:** Runtime type error, or silent broadcasting that produces per-token rewards when per-sequence was intended.

### Sparse Binary Rewards with Small Groups
**Pattern:** Reward is `{0, 1}` with no shaping, combined with small `G`. Most groups are all-zero or all-one, so advantages collapse to zero.

**Symptoms:** Learning is slow or absent even though the reward function is correct. Increasing `G`, adding reward shaping, or adding a small continuous component resolves it.

---

## Gradient and Optimization Pitfalls

### Reference Model Not Frozen
**Pattern:** The reference model (used for the KL term and, in some setups, `log_pi_old`) is constructed by reference or copy but its parameters are left with `requires_grad=True`. The optimizer then updates it alongside the policy.

**Symptoms:**
- KL divergence stays pinned near zero across training — the "reference" drifts with the policy
- The intended regularization vanishes; training diverges or produces degenerate outputs
- Memory usage is higher than expected because reference-model gradients are materialized

**How to detect:**
```python
assert all(not p.requires_grad for p in ref_model.parameters()), \
    "reference model has trainable parameters"
# And confirm the reference model is a distinct object, not an alias:
assert ref_model is not policy_model
```

### Missing `.detach()` on Reference Outputs
**Pattern:** Reference model outputs are used inside the loss without `.detach()` or a `torch.no_grad()` context. Gradients flow through the reference graph even though its parameters are frozen, inflating memory and potentially interacting badly with accumulated graphs across steps.

**Symptoms:** Out-of-memory errors that scale with sequence length more than expected; slower-than-expected backward passes.

**How to detect:** Wrap reference computation in `with torch.no_grad():` and confirm loss is identical (it should be, if detach was intended).

### In-Place Ops Breaking Autograd
**Pattern:** Masking or padding via in-place assignment (`tensor[mask] = 0`, `tensor.mul_`) on a tensor that's part of the autograd graph.

**Symptoms:** `RuntimeError: one of the variables needed for gradient computation has been modified by an inplace operation`. Usually surfaces on the first `.backward()` call.

**How to detect:** Run with `torch.autograd.set_detect_anomaly(True)` to localize the offending op.

### Loss Not Connected to Policy Parameters
**Pattern:** A computation in the loss path uses `.item()`, `.tolist()`, or a numpy round-trip that breaks the gradient graph. The loss is numerically correct but `loss.backward()` produces zero gradients for the policy.

**Symptoms:** Gradient norm is zero or near-zero. Loss is non-trivial but the policy doesn't change.

**How to detect:**
```python
total_norm = sum(p.grad.norm().item() ** 2 for p in model.parameters() if p.grad is not None) ** 0.5
assert total_norm > 1e-8, "policy gradients are vanishing"
```

---

## Configuration Pitfalls

### SFT-Scale Learning Rate
**Pattern:** A learning rate appropriate for supervised fine-tuning (e.g. 1e-5 to 5e-5) is reused for RL post-training, where stable updates typically require 1e-7 to 5e-6.

**Symptoms:** Loss and KL oscillate wildly. Model outputs degrade into gibberish within a handful of steps.

**How to detect:** Log KL per step. If it exceeds typical bounds (e.g. > 1.0) within the first few steps, LR is likely too high.

### KL Coefficient Dominates the Loss
**Pattern:** `beta` is large enough that the KL term swamps the policy gradient term. The optimizer minimizes loss by keeping the policy identical to the reference.

**Symptoms:** Policy outputs are indistinguishable from the reference model. Advantage-weighted loss contribution is small compared to the KL contribution.

**How to detect:** Log the two loss components separately. If the KL term is consistently ≥ 10× the policy-gradient term, `beta` is too large.

### Clip Range Too Narrow
**Pattern:** The PPO-style clip epsilon is tight enough (e.g. 0.01-0.05) that almost every ratio is clipped, so most samples contribute zero gradient.

**Symptoms:** Training proceeds but barely progresses. Fraction-of-clipped-samples is near 1.0.

### `num_generations` Too Small
**Pattern:** `G ≤ 2`. With `G=1`, `std` is undefined; with `G=2`, `std` is extremely noisy and reward-normalized advantages are near-random.

**Symptoms:** Training is unstable even with correct epsilon, reward, and log-prob code.

### A Read-Only Configuration That Is Itself the Specification
**Pattern:** The configuration values live in a script you are told not to modify, and one of them flips a code path in the editable code (`scale_rewards`, `beta`, a temperature, a dtype). Reading the config carefully tells you which branch *should* run — and therefore which branch is defective when it does not.

**Symptoms:** Every constant in the editable code looks plausible on its own, and the defect is a branch that runs when it should not, or a branch that is skipped when it should.

**How to detect:** For each config field, write down the code path it selects, then confirm the code takes that path. A field whose documented meaning contradicts the branch it lands in is the finding.