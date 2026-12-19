# RL Post-Training Diagnostic Workflow

## Table of Contents
- Triage: Identify the Failure Mode
- Stage 1: Reward Pipeline Verification
- Stage 2: Advantage Computation Verification
- Stage 3: Log-Probability Verification
- Stage 4: Loss and Gradient Verification
- Stage 5: End-to-End Sanity Checks

---

## Triage: Identify the Failure Mode

Before diving into individual components, characterize the failure:

| Observation | Likely culprit | Start at |
|-------------|---------------|----------|
| Model outputs unchanged from base model | Zero advantages or zero gradients | Stage 2 |
| Loss is flat (not changing) | Zero advantages, broken log-probs, or gradient issue | Stage 2, then 3 |
| Loss is NaN | Numerical issue in log-probs or very large gradients | Stage 3 |
| Rewards are all zero | Decoding strips valid completions, or reward fn mismatch | Stage 1 |
| Rewards vary but model doesn't improve | Advantage computation bug | Stage 2 |
| Model degenerates (gibberish) | Learning rate too high, KL penalty broken | Stage 4 |

**One rule spans every stage:** each check compares an observed value against an
expected value that came from a *document* — an invariant, a spec table, a
reference implementation. If you cannot name where the expected value came from,
the check is inconclusive. Escalate to a documented source
(`references/completion-shape-contract.md`, the invariant table, `F.log_softmax`)
rather than settling on a plausible expectation.

---

## Stage 1: Reward Pipeline Verification

### 1.1 Check Decoding Round-Trip
Verify that text survives the decode pipeline intact.

```python
import torch
from transformers import AutoTokenizer

tokenizer = AutoTokenizer.from_pretrained("model-name")

# Test with plain text (no special formatting)
test_cases = [
    "The answer is 42",
    "<answer>100</answer>",
    "Simple plain text response",
]

for text in test_cases:
    input_ids = tokenizer(text, return_tensors="pt")["input_ids"]
    decoded = decode_and_strip_padding(input_ids, tokenizer)
    print(f"Input:   '{text}'")
    print(f"Decoded: '{decoded[0]}'")
    assert len(decoded[0]) > 0, f"Decoding blanked: '{text}'"
```

### 1.2 Check Reasoning-Block Handling Against the Contract
The expected output for each completion shape is tabulated in
`references/completion-shape-contract.md`. Fill in that column **first**, from the
table, before reading the implementation — and give every case a `source` naming
the row it came from, so a disagreement points at a row rather than at your guess.

```python
tokenizer = AutoTokenizer.from_pretrained("model-name")

# (input_text, expected_predicate, contract_source) — expectations taken from
# references/completion-shape-contract.md, NOT from the code under test.
cases = [
    ("plain answer 42",
     lambda s: len(s.strip()) > 0,                          "row 1: pass-through"),
    ("<think>2+2=4</think>The answer is 4",
     lambda s: s.strip() == "The answer is 4",              "row 2: after close"),
    ("<think>still reasoning, no close",
     lambda s: s.strip() == "",                             "row 3: incomplete -> empty"),
]

failures = []
for text, expected, source in cases:
    ids = tokenizer(text, return_tensors="pt")["input_ids"]
    actual = decode_and_strip_padding(ids, tokenizer)[0]
    ok = expected(actual)
    print(f"[{'OK' if ok else 'BUG'}] expected={source} | actual={actual!r}")
    if not ok:
        failures.append((source, actual))

assert not failures, f"contract violations: {failures}"
```

Two branches from here:

- **A case prints `BUG`** → the implementation contradicts a named contract row.
  That is positive evidence of a defect: fix the branch that row describes and
  re-run. Do not loosen the predicate so it passes, and do not adopt the
  observed value as the new expectation.
- **All cases print `OK`** → the decoding contract holds. Stop inspecting this
  function and move to the next stage; a green contract row is not a lead.

Before trusting an all-green run, sanity-check the check: temporarily invert the
branch you suspect and confirm at least one case turns red. If nothing changes
color, the harness cannot see the bug you are looking for.

### 1.3 Check Reward Function Output
Feed known-good and known-bad completions to the reward function:

```python
good_completion = "The answer is <answer>42</answer>"
bad_completion = "I don't know"

r_good = reward_fn(good_completion)
r_bad = reward_fn(bad_completion)
print(f"Good reward: {r_good}, Bad reward: {r_bad}")
assert r_good > r_bad, "Reward function doesn't discriminate"
```

---

## Stage 2: Advantage Computation Verification

### 2.1 Check Epsilon Value
Read the source code and verify the epsilon constant:

```python
import re

with open("path/to/grpo_trainer.py") as f:
    source = f.read()

# Find the advantage normalization line
pattern = r"advantages\s*=.*\(std.*\+\s*([\d.eE+-]+)\)"
match = re.search(pattern, source)
if match:
    epsilon = float(match.group(1))
    print(f"Epsilon = {epsilon}")
    assert epsilon < 1.0, f"Epsilon {epsilon} is way too large"
    assert epsilon > 0, f"Epsilon must be positive"
```

### 2.2 Check Advantage Magnitudes
With synthetic rewards, verify advantages are meaningful:

```python
import torch

rewards = torch.tensor([1.0, 0.0, 0.5, 0.0])
num_generations = 4

grouped = rewards.view(-1, num_generations)
mean = grouped.mean(dim=1).repeat_interleave(num_generations, dim=0)
std = grouped.std(dim=1).repeat_interleave(num_generations, dim=0)

epsilon = <value from source>
advantages = (rewards - mean) / (std + epsilon)

print(f"Advantages: {advantages}")
print(f"Max abs advantage: {advantages.abs().max():.4f}")
assert advantages.abs().max() > 0.1, "Advantages are effectively zero"
```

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
from trl.trainer.utils import selective_log_softmax

torch.manual_seed(42)
logits = torch.randn(3, 5, 10, dtype=torch.float32)
index = torch.randint(0, 10, (3, 5))

result = selective_log_softmax(logits, index)

# Reference: full log_softmax + gather
expected = F.log_softmax(logits, dim=-1).gather(-1, index.unsqueeze(-1)).squeeze(-1)

max_diff = (result - expected).abs().max()
print(f"Max difference from F.log_softmax: {max_diff:.6f}")
assert torch.allclose(result, expected, atol=1e-5), f"Mismatch: {max_diff}"
```

### 3.3 Check Dominant Token Log-Prob

```python
import torch
from trl.trainer.utils import selective_log_softmax

# Create a near-one-hot distribution
logits = torch.tensor([[[10.0, 0.0, 0.0]]], dtype=torch.float32)
index = torch.tensor([[0]])  # the dominant token

log_prob = selective_log_softmax(logits, index)
print(f"Dominant token log-prob: {log_prob.item():.6f}")

# Should be negative and close to zero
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

---

## Stage 5: End-to-End Sanity Checks

### 5.1 Overfit on One Example
Restrict training to a single prompt with clear right/wrong answers. After a few steps, the model should shift probability toward the high-reward completion. If it doesn't, the bug is in the training loop, not the data.

### 5.2 Gradient Probe
Zero out advantages for all but one completion and check that the loss gradient only reflects that completion's probability.

### 5.3 Manual Forward Pass
Pass a batch through each pipeline stage manually, checking intermediate values against expected ranges at each step. This isolates the buggy stage without needing to run full training.
