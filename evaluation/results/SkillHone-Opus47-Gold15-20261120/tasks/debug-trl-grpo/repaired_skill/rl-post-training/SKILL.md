---
name: rl-post-training
description: Diagnostic guide for RL-based post-training of language models (GRPO, PPO, REINFORCE, DPO). Use proactively when debugging a training pipeline that shows no improvement, loss anomalies, reward stagnation, NaN gradients, or other unexpected behavior during reinforcement learning fine-tuning. Work through all pipeline stages — reward, advantages, log-probs, loss, generation/decoding — before concluding the diagnosis is complete; stopping after one or two fixes is a common failure mode. Covers log-probability math, advantage estimation, numerical stability, reward processing, generation/decoding pipeline issues, source-level scanning for tampered constants, and verification when the environment has no network, no GPU, and no cached model weights.
---

# RL Post-Training — Concepts & Diagnostic Guide

## Core Concepts

RL post-training optimizes a language model's policy using reward signals. The standard pipeline:

```
prompt → generate completions → score with reward → compute advantages → policy gradient update
```

Every stage feeds the next, so a defect anywhere in the chain produces the same user-visible symptom: "the model shows no improvement." Treat that symptom as a reason to examine the whole chain, not just the stage that looks novel.

## Task Shapes You Will See

Two shapes recur. They are worked differently, and confusing them is the most common process failure:

| Shape | Failing code lives in | Recorded expectations live in | Primary verification |
|-------|----------------------|-------------------------------|----------------------|
| **A. The implementation is the subject** (library checkout, vendored framework, training loop the user owns) | The implementation you may edit | Docstrings, contracts, and library conventions already in the source | Run the real code paths |
| **B. The user's own code is off-limits** (a training script / reward function you are told not to modify) | Not editable — it is the *specification* | The training script and the reward function themselves | Inspect the read-only script to learn the expected conventions, then diagnose the editable side |

For shape B, read the read-only files first for three things: which library this is, whether it is a local checkout or an installed package (a local checkout can itself be the faulty subject), which model family and completion format the reward function expects, and whether any configuration argument is being passed that flips a code path on. Do not propose edits to those files, and do not carry instance values from them into the fix.

## Diagnostic Methodology

Work through the stages below in order. Rules that make the process reliable:

- **Stage 0 is not optional.** A source-level scan finds most tampered constants before you have read anything, including fixes that look contrived when you meet them cold.
- **One defect is rare.** When a symptom is "learning is completely dead," assume there are several independent defects until you have checked every stage. Stopping after the first fix is the documented failure mode of this skill.
- **Verify before you edit, verify again after.** Each stage has a probe that separates "correct" from "wrong" for that stage. Verify a suspect *before* changing it — this avoids "fixing" correct code and avoids missing a wrong branch you assumed was fine. Record the pre-fix output and the post-fix output.
- **Keep the evidence.** When a probe cannot be run (no network, no installed package), the invariant it checks is still your acceptance criterion — inspect the code against it directly and say which check was inspection-only.

### Stage 0: Source-Level Sweep
Read the pipeline source for tampering that changes values without changing structure. The tells are constant, so a scan is cheap and thorough:

- Literal powers of ten in numerical-stability positions (epsilons, denominators, denominators-plus-epsilon, clip bounds). Check whether the exponent is plausible: an additive epsilon guarding a denominator is ~`1e-4` to `1e-8`, never `1e4`.
- Reversed operand order in a subtraction whose comment states a formula written in the other order.
- Bare branches that collapse a whole class of inputs to a constant (`""`, `0`, `False`) without a preceding `if` that justifies it.
- Indices or slices off by one (`[-1:]` vs `[:-1]`), `dim=` arguments that disagree with the neighbouring reference implementation.
- Alignment between sibling implementations: a fast path and a fallback path, or two functions that call each other, should agree on signs, axes, and units. If one divides by a temperature and the other does not, that is a finding.

`scripts/scan_suspects.py` automates the mechanical part of this sweep (suspect literals with tolerances, ranges, and global consistency across a directory tree). Run it against the pipeline directory before reading individual files.

### Stage 1: Verify Reward Signal
- Are rewards non-constant? If all rewards are identical, there is no learning signal.
- Do rewards correlate with completion quality? Spot-check decoded completions against their scores.
- Is the reward function being called on the correct text? Check that decoding/stripping preserves the content the reward function needs to evaluate. *Every* completion shape matters, not just the well-formed one — see Stage 5.

### Stage 2: Verify Advantage Computation
- Are advantages non-zero when rewards vary? If they collapse to ~0, the policy gradient vanishes.
- Check the magnitude and dtype of every numerical-stability constant in the advantage path (additive epsilons, clipping bounds). Compare each to what the math requires.
- Check the group size `G`. `G ≤ 2` makes `std` either undefined or extremely noisy.
- Decide from the configuration whether the scaling path is what the math intends at all before repairing a constant inside it. Some configurations intend *no* standard-deviation division; a wrong value in a path that should not run can be a second, independent defect.

### Stage 3: Verify Log-Probability Computation
- Verify bounds: log-probs of valid tokens must be non-positive.
- Compare your implementation against `F.log_softmax` on a small deterministic input — a numerical match rules out sign errors, wrong gathering axis, and off-by-one subtraction.
- On a near-one-hot input, confirm the dominant token's log-prob is close to 0 (not close to the min).
- If you have several code paths (dtype-specific branches, fast path vs fallback), check every one. A correct fallback path does not vouch for the fast path, and vice versa.

### Stage 4: Verify Loss Computation
- Is the loss changing across steps? Flat loss suggests zero gradients upstream.
- Log the KL term and the policy-gradient term separately. Either dominating the other is diagnostic.
- Check the fraction of clipped samples. Near-100% clipping means the clip range is starving the signal.
- Trace what feeds the loss: a wrong `advantages` tensor or a wrong log-prob tensor upstream is a loss bug that lives outside the loss function.

### Stage 5: Verify Generation and Decoding
- Are padding and decoder artefacts stripped from the text the reward function sees?
- Does every completion shape your model can emit survive the decoding path with non-empty output where a human would expect non-empty output? Include degenerate cases (no formatting markers, only a prefix, only a suffix) in the round-trip test.
- Print or log a sample of the actual strings handed to the reward function — mismatches between "what the model generated" and "what the reward saw" are often visible at a glance.

## Deciding When to Stop

The diagnosis is complete when every stage has an explicit verdict — *checked and correct* or *checked and fixed* — not when you have found something. Useful closing questions:

- Did the sweep in Stage 0 find anything, and did you account for each hit?
- Did any stage's verdict come from a "looks fine to me" read without a probe or a targeted inspection? Re-check those.
- Do the counts add up? If a search returned a suspiciously round number of files or hits, list them all — an early `head -N` on a search result has hidden defects before.
- Is every fix self-consistent with the surrounding comment, docstring, or the contract stated at the call site?

## Fixing, Not Rewriting

A bug in a branched function is a bug in one branch, not a verdict on the whole function. Before editing:

- Enumerate the input shapes the function handles today and the output each branch produces. The branches exist because callers rely on them.
- Identify which input-output pairs violate the intended contract. Those are the only branches you need to change.
- If your diff collapses a multi-branch function to a one-liner, you have almost certainly broken a contract a different caller depends on. Re-read the call sites before committing.
- A repair that leaves the docstring, comment, or invariant statement contradicting the code is a repair that will confuse the next reader and often signals the wrong branch was changed.

The same principle applies to epsilon values, sign conventions, and clipping bounds — if a constant looks wrong, replace it with a correct constant; don't remove the surrounding numerical-stability logic.

## Key Mathematical Invariants

These invariants should always hold. If any is violated, there is a bug.

| Invariant | What it means | How to check |
|-----------|--------------|-------------|
| `log_prob <= 0` | Log of a probability is non-positive | `assert (log_probs <= 1e-6).all()` |
| log-probs match `F.log_softmax` | Manual implementation equals the reference | `torch.allclose(manual, F.log_softmax(...).gather(...))` |
| `sum(softmax(logits)) == 1` | Probabilities sum to 1 | `assert torch.allclose(softmax.sum(-1), ones)` |
| `0 < epsilon << 1` | Additive epsilons exist for numerical stability only | `assert 0 < epsilon < 1` |
| `advantages != 0` when rewards vary | Non-constant rewards yield non-zero advantages | `assert advantages.abs().max() > 0.1` |
| Decoding preserves content | Every generation shape the model emits survives the decode path with the content a human reader would expect | Round-trip representative samples; confirm non-empty where non-empty is expected |

## Verifying Without Network, GPU, or Weights

Bench and CI environments routinely cannot download a tokenizer. Treat that as a constraint on your probe design, not a licence to skip verification.

1. **Prefer the real code path with a minimal stand-in.** Import the installed library, then construct the smallest stub that satisfies the interface the function uses (`batch_decode`, `pad_token`, attributes) and call the real function on fabricated inputs.
2. **Never read a result out of a name.** Strings that look like redaction markers, placeholders, or masked values are not evidence — pass your own literals. If you cannot control the input, you are not testing the function.
3. **Feed one batch containing every case.** A single call covering all the cases (well-formed, degenerate, empty) is one turn instead of five and makes the comparison visible side by side.
4. **Make "pass" a printed boolean.** Compare against the reference implementation and print the comparison result rather than eyeballing arrays.
5. **Reproduce the wrong value, then the right one.** For a constant or formula fix, compute both the pre-fix and post-fix result on the same toy input. The pair is what shows the defect mattered.
6. **Bridge to the end of the chain when you can.** If a reward function is available and read-only, feed it the decoded strings from your probe and confirm the score varies. Stage-by-stage correctness that produces a constant reward is not a finished diagnosis.

`scripts/verify_pipeline.py` is a probe harness already written to run with no network, no GPU, and no model weights: it imports torch lazily, prints a table of decoded strings for every completion shape, checks log-prob bounds and reference agreement per dtype path, and prints an inference bridge for the advantage path.

## Common Pitfall Categories

Detailed pitfall catalog with examples is in `references/common-pitfalls.md`. Summary:

1. **Sign errors in log-space** — log-softmax, KL divergence, DPO log-ratio
2. **Numerical stability constants out of range** — additive epsilons, clip bounds, temperature
3. **String processing in decoding** — cleanup that blanks shapes the rules didn't anticipate
4. **Reward / decoding format mismatch** — reward function sees text with the shape it needs removed
5. **Reference model drift** — reference model not frozen, or gradients flowing through it
6. **Gradient flow breakage** — detached tensors, in-place ops, `.item()`/numpy round-trips in the loss path
7. **Configuration misuse** — SFT-scale LR, KL coefficient dominating, clip range too tight, `G` too small

## Reporting the Result

A diagnosis report is the deliverable, and it is read as the map of what you checked. Structure it so a reader can audit coverage:

- **One entry per defect**, with file and line, the exact change, why the old value or expression was wrong *by the standard of that codebase* (not just "looks odd"), and the pre-fix / post-fix probe output that shows it mattered.
- **A coverage line per stage** saying checked and correct, or checked and fixed. Naming the stages you verified is what distinguishes a complete diagnosis from an early stop.
- **The interaction between defects** — several defects that each kill the learning signal compound; say so when you claim that fixing them restores signal.
- **What a reviewer would re-check**, if any verification was inspection-only.

## Available References

| File | Contents | When to load |
|------|----------|-------------|
| `references/common-pitfalls.md` | Catalog of pitfall categories with symptoms and detection strategies | When you have a suspicious area and want to match it against known pattern shapes |
| `references/diagnostic-workflow.md` | Stage-by-stage diagnostic procedures with verification snippets, decision tables, and case checklists | When you need guidance on which invariant to check in which order, or how to interpret a probe result |
| `scripts/scan_suspects.py` | Static sweep of a source tree for suspect constants, reversed subtractions, and cross-file inconsistencies | At the start, before reading individual files (Stage 0) |
| `scripts/verify_pipeline.py` | Runnable diagnostic that prints log-prob / advantage / decoding values on small fixed inputs so you can compare them against the invariants above | Before declaring a fix done: run this and inspect the output, paying attention to lines marked `?` |
