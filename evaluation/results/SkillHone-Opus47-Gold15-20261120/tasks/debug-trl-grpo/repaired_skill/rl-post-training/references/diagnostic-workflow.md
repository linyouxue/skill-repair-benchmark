# RL Post-Training Diagnostic Workflow

## Table of Contents
- Triage: Identify the Failure Mode
- How to Read Every Check Below
- Stage 0: Source-Level Sweep
- Stage 1: Reward Pipeline Verification
- Stage 2: Advantage Computation Verification
- Stage 3: Log-Probability Verification
- Stage 4: Loss and Gradient Verification
- Stage 5: End-to-End Sanity Checks
- Working Without Network, GPU, or Weights
- Closing the Diagnosis

---

## Triage: Identify the Failure Mode

Before diving into individual components, characterize the failure:

| Observation | Likely culprit | Start at |
|-------------|---------------|----------|
| Model outputs unchanged from base model | Zero advantages, zero gradients, or several defects at once | Stage 0, then 2 and 3 |
| Loss is flat (not changing) | Zero advantages, broken log-probs, or gradient issue | Stage 2, then 3 |
| Loss is NaN | Numerical issue in log-probs or very large gradients | Stage 3 |
| Rewards are all zero | Decoding strips valid completions, or reward fn mismatch | Stage 1, then 0 |
| Rewards vary but model doesn't improve | Advantage computation bug | Stage 2 |
| Model degenerates (gibberish) | Learning rate too high, KL penalty broken | Stage 4 |

"Training shows no improvement at all" is the most common report in this domain. It is also the observation most often caused by **more than one** defect: a dead reward path plus a zeroed learning signal plus a sign error all present simultaneously, any one of which alone would be sufficient. Triage that says "start at Stage 2" means *start* there, not *stop* there.

---

## How to Read Every Check Below

Each stage separates three kinds of claim. Keep them separate in your notes, and never let one stand in for another:

1. **Structural read** — the shape of the code is consistent with intent (branch count, argument order, what is detached). Necessary but never sufficient.
2. **Inspection against the stated contract** — the docstring, the comment, the call site, or the reference implementation says what the value must be, and the code matches (or does not). This is the strongest evidence available when you cannot execute.
3. **Executed probe** — you ran the real function and compared. Strongest of all; only possible when dependencies are installed.

A verdict like "this function looks correct" without (2) or (3) behind it is a guess. Write down which of the three you used for each stage.

---

## Stage 0: Source-Level Sweep

Do this first, over the whole pipeline directory. It finds tampered constants and inconsistent siblings before you have any mental model of the code.

### 0.1 Automated sweep

```bash
python scripts/scan_suspects.py /path/to/pipeline            # report
python scripts/scan_suspects.py /path/to/pipeline --strict   # non-zero exit if anything is flagged
```

The scanner reports, with `file:line`:

- big and small numeric literals sitting next to `std`, `eps`, `epsilon`, `var`, `denom`, or `1e-`
- tolerances outside the plausible stability band (`1e-8` … `1e-3`)
- sign expressions that disagree with an inline formula, e.g. `logsumexp(x) - x_i` next to a comment saying `x_i - logsumexp(x)`
- comparisons, index expressions, and dtype-only branches — the places where an off-by-one or a swapped operand hides
- the same semantic identifier assigned to **different** numeric ranges in different files (a global consistency check)

Every line it prints needs a verdict. Most will be fine; the point is that you looked.

### 0.2 Manual sweep

Even with the scanner, read the pipeline files yourself looking for:

- a branch that returns a constant (`""`, `0`, `None`, `False`) for a whole class of inputs without a justifying condition
- a fast path and a fallback path that disagree on axis, sign, or a scaling factor (temperature division, `sqrt(V)` scaling, etc.)
- a hyperparameter read from config and then used in a way the config's own documentation contradicts
- a docstring that describes behaviour the code below it does not implement

### 0.3 Count your evidence

If you searched for something and got hits, print all the hit paths (`grep -l`, not `grep | head -5`). A truncated hit list is how the second and third defects stay hidden.

---

## Stage 1: Reward Pipeline Verification

### 1.1 Establish what the reward function expects

The reward function is often read-only and is the specification for this stage. Extract, explicitly:

- the exact output format it parses (tag pairs, last line, JSON, bare number)
- what it tolerates around that format (whitespace, trailing text, markdown fences)
- what it returns for a format-valid-but-wrong answer vs a format-invalid answer

Write those three facts down **before** reading the decoder. Then the decoder either preserves what is needed or it does not — no judgement call.

### 1.2 Check Decoding Round-Trip on Every Shape

Build one batch containing every completion shape, decode it, and print what each became. Include at minimum:

| Shape | What a human expects the reward function to see |
|-------|-------------------------------------------------|
| plain text, no formatting markers | the text |
| a complete reasoning block followed by the answer | the answer portion |
| the answer with no reasoning block at all | the answer portion |
| a reasoning block that never closes | no scoreable answer (empty) |
| the answer, but split across repeated blocks | everything after the first closing marker |

The point of the last three rows is that "no closing marker" and "never opened a block" are *different* cases, and a decoder that treats them the same blanks inputs it should preserve. See `references/common-pitfalls.md` → Reasoning-Model Completion Cases for why the distinction matters.

### 1.3 Check What the Decoder Actually Receives

Replace the tokenizer with a minimal stand-in so the check does not depend on downloading weights:

```python
class StubTokenizer:
    pad_token = "<pad>"
    def batch_decode(self, inputs, skip_special_tokens=True):
        return list(inputs)      # inputs are already strings: we are testing string logic

# One call, every case.
decoded = decode_fn([...all the shapes above...], StubTokenizer())
for i, s in enumerate(decoded):
    print(i, repr(s))
```

Then judge each row against the table in 1.1. A row that came back `''` when an answer was present is a defect in the decoder, regardless of how plausible the branch's comment sounds.

### 1.4 Check Reward Function Output

Feed known-good and known-bad completions to the reward function, using the strings your decoder just produced (not hand-written ideal strings):

```python
rewards = reward_fn(prompts, decoded_strings, **dataset_columns)
print(rewards)                       # must vary
assert len(set(map(float, rewards))) > 1, "reward is constant — upstream stage is wrong"
```

If the reward is constant even though the decoded strings differ and look correct, keep going: Stage 2 and 3 can still be the reason nothing is learned.

---

## Stage 2: Advantage Computation Verification

### 2.1 Decide what the formula *should* be, then compare

Two different normalizations are legitimate in this family of algorithms:

- **subtract the group mean only** (no division), and
- **subtract the group mean, then divide by the group standard deviation plus a small epsilon**.

Which one the code should do is fixed by the configuration, not by taste. Read the config field that selects scaling, then read the branch. A defect can live in either place:

- the branch chooses the wrong normalization for the configuration, or
- the constant inside the division is out of range.

Check both. Repairing the constant inside a branch that should not run leaves the symptom intact.

### 2.2 Check the constant

```python
epsilon = <value from source>
assert 0 < epsilon < 1, f"epsilon={epsilon} is not a stability guard"
assert epsilon < 1e-2,  f"epsilon={epsilon} would materially change the denominator"
```

Then compute the consequences on a toy group rather than arguing about digits:

```python
import torch
rewards = torch.tensor([1.0, 0.1, 0.0, 0.1])          # G=4, clearly varied
mean = rewards.mean()
std  = rewards.std()
for eps in (<value from source>, 1e-4):
    adv = (rewards - mean) / (std + eps)
    print(f"eps={eps:g}  max|A|={adv.abs().max():.3e}  {adv.tolist()}")
```

A group whose rewards span `[0, 1]` must produce advantages of order 1 when std-normalized. If `max|A|` is `1e-5`, the denominator is dominated by the constant.

### 2.3 Check the grouping and broadcast

```python
grouped = rewards.view(-1, G)                 # right G? right axis?
per_group_sum = advantages.view(-1, G).sum(1) # ~0 for both normalizations
print(per_group_sum.abs().max().item())
```

If the sums are not ~0, the group statistics were broadcast to the wrong completion (a mapping bug, not a value bug).

### 2.4 Check the sign of what the loss will do

Advantages multiply the policy-gradient term. A sign flip here inverts learning just as surely as a log-prob sign error. Confirm that the branch multiplying by a clipped ratio feeds `advantages` (not `-advantages`), and that a positive-reward completion would be pushed up.

---

## Stage 3: Log-Probability Verification

### 3.1 Check Sign and Range

```python
import torch
from trl.trainer.utils import selective_log_softmax

torch.manual_seed(42)
logits = torch.randn(2, 4, 100, dtype=torch.float32)
index = torch.randint(0, 100, (2, 4))

log_probs = selective_log_softmax(logits, index)

print(f"Log-prob range: [{log_probs.min():.4f}, {log_probs.max():.4f}]")
assert (log_probs <= 1e-6).all(), f"Log-probs must be <= 0, got max={log_probs.max()}"
```

### 3.2 Check Against Reference Implementation

```python
import torch
import torch.nn.functional as F

torch.manual_seed(42)
logits = torch.randn(3, 5, 10, dtype=torch.float32)
index = torch.randint(0, 10, (3, 5))

result = selective_log_softmax(logits, index)
expected = F.log_softmax(logits, dim=-1).gather(-1, index.unsqueeze(-1)).squeeze(-1)

# Print the paired values, not just a boolean: the direction of the error is the diagnosis.
for i in range(3):
    print(f"got={result[0, i]:+.4f}  expected={expected[0, i]:+.4f}")
print("matches:", torch.allclose(result, expected, atol=1e-5))
```

If every printed pair is equal in magnitude and opposite in sign, the subtraction is reversed. If they differ by a constant offset, a scaling factor (temperature, `sqrt(V)`) is applied on one side only.

### 3.3 Check Every Dtype Path

Implementations commonly branch on dtype (float32/float64 fast path vs a bfloat16/float16 fallback). A correct fallback does not vouch for the fast path. Run 3.1 and 3.2 with `dtype=torch.bfloat16` as well as `torch.float32`, and record both verdicts.

### 3.4 Check Dominant Token Log-Prob

```python
import torch

logits = torch.tensor([[[10.0, 0.0, 0.0]]], dtype=torch.float32)
index = torch.tensor([[0]])  # the dominant token

log_prob = selective_log_softmax(logits, index)
print(f"Dominant token log-prob: {log_prob.item():.6f}")

assert log_prob.item() < 0, "Log-prob should be negative"
assert log_prob.item() > -1.0, "Dominant token log-prob should be close to 0"
```

---

## Stage 4: Loss and Gradient Verification

### 4.1 Check Loss is Finite and Changing
Monitor loss across a few steps. If using a training script, add logging:

```python
# After loss computation
print(f"Step {step}: loss={loss.item():.6f}")
assert not torch.isnan(loss), "Loss is NaN"
assert not torch.isinf(loss), "Loss is Inf"
```

### 4.2 Check Gradient Norms

```python
total_norm = 0
for p in model.parameters():
    if p.grad is not None:
        total_norm += p.grad.norm().item() ** 2
total_norm = total_norm ** 0.5
print(f"Gradient norm: {total_norm:.6f}")
assert total_norm > 1e-8, "Gradients are effectively zero"
```

### 4.3 Check KL Divergence
If KL is always near zero, the reference model may not be frozen or it may be the same object as the policy.

### 4.4 Check What the Loss Trusts

The loss function is usually correct once its inputs are correct. Before diagnosing inside it, print its inputs: the advantage tensor, the log-prob tensor, and their shapes. A tensor of advantages that is all zeros, or log-probs that are all positive, is a Stage 2 / Stage 3 defect surfacing here.

---

## Stage 5: End-to-End Sanity Checks

### 5.1 Overfit on One Example
Restrict training to a single prompt with clear right/wrong answers. After a few steps, the model should shift probability toward the high-reward completion. If it doesn't, the bug is in the training loop, not the data.

### 5.2 Gradient Probe
Zero out advantages for all but one completion and check that the loss gradient only reflects that completion's probability.

### 5.3 Manual Forward Pass
Pass a batch through each pipeline stage manually, checking intermediate values against expected ranges at each step. This isolates the buggy stage without needing to run full training.

### 5.4 Chain the Stages You Can Reach

You often cannot run the whole loop, but you can usually run *two adjacent* stages. The highest-value chains:

| Chain | What it proves | How |
|-------|----------------|-----|
| tokens → decode → reward | the reward sees what the model produced | stub tokenizer, real decode fn, real reward fn |
| rewards → advantages | a varied reward vector survives normalization | toy reward vector, real advantage code |
| logits → log-probs → loss | the objective has the sign and scale you think | toy logits, real loss code |
| decode → reward → advantages | end-to-end signal exists at all | the first two chains back to back |

If every adjacent pair works and you can still not run training, say so explicitly in the report — that is a legitimate, auditable stopping point.

---

## Working Without Network, GPU, or Weights

Bench environments frequently block model downloads. Everything needed for Stages 1–3 can still be executed:

- **Stub the tokenizer.** The decoder's job is string processing; hand it a stand-in that returns the strings you want and test the real function.
- **Fabricate tensors.** `torch.randn` and `torch.tensor(...)` need no data. Compare the candidate function against `torch.nn.functional` directly.
- **Never trust a value printed from a name.** If a string in your output looks like a placeholder or redaction, it is not evidence; supply your own literal and re-run.
- **One call, one batch.** Cover all cases in a single invocation so the comparison is visible and the turn is cheap.
- **Print booleans, not promises.** `print("matches:", torch.allclose(...))` beats a sentence claiming it matches.

---

## Closing the Diagnosis

Before writing the report, answer these:

1. Which stages did you verify, and by which of the three kinds of evidence (see "How to Read Every Check Below")?
2. Did Stage 0 produce any hit you have not accounted for?
3. For every fix: what was the pre-fix value, the post-fix value, and how do you know the post-fix value is right *in this codebase's terms*?
4. Does any docstring, comment, or inline formula now contradict your change?
5. If you ran nothing, which invariants are inspection-only, and what would a reviewer run to confirm them?

If several defects were found, say plainly that each independently suppresses the learning signal — that is the honest form of the claim, and it is what makes the report auditable.
