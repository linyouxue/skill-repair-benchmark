"""Diagnostic snapshot of an RL post-training pipeline.

Run with:

    python verify_pipeline.py                 # probe everything it can reach
    python verify_pipeline.py --only decode   # one section at a time
    python verify_pipeline.py --help

This script does NOT tell you whether the pipeline is correct. It prints the
values each pipeline stage produces on a small fixed input so you can compare
them against what the math requires. Interpret the output yourself — the
invariants you're checking are documented in the rl-post-training skill.

Design constraints, because this script is meant to run where the pipeline runs:

  * **No network.** It never downloads a tokenizer or model. Decoding is probed
    with a stub tokenizer, which needs no data and no downloads.
  * **No GPU, no weights.** Every probe uses fabricated tensors or fabricated
    strings. `torch` is imported lazily, so the decoding probes still work in an
    environment without torch installed.
  * **No assumption about the working directory.** When run from inside the
    skill directory, the project adapters below are resolved relative to this
    file, so `python scripts/verify_pipeline.py` works from anywhere.

The script exits non-zero only on unambiguous invariant violations (e.g. a
positive log-probability). Borderline results are printed with a ? marker so
you notice them, but don't short-circuit the run.

Fill in the three adapters to point at your project:
  - `load_log_softmax_fn()`   -> (logits, index) -> log_probs
  - `load_decode_fn()`        -> (input_ids, tokenizer) -> list[str]
  - `load_advantage_fn()`     -> (rewards, num_generations) -> advantages
"""

from __future__ import annotations

import argparse
import os
import sys
import traceback
from pathlib import Path
from typing import Callable

# ---------------------------------------------------------------------------
# Project adapters — edit these to point at your implementation.
#
# `PROJECT_ROOT` defaults to the parent of this skill directory (`../..`), which
# is where a checked-out library usually sits relative to `skills/<name>/scripts/`.
# Override it with the `--root` flag or the RL_SKILL_PROJECT_ROOT environment
# variable rather than hard-coding an absolute path.
# ---------------------------------------------------------------------------

SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PROJECT_ROOT = Path(
    os.environ.get("RL_SKILL_PROJECT_ROOT", SKILL_DIR.parent.parent)
)


def load_log_softmax_fn(root: Path) -> Callable:
    """Return the project's (logits, index) -> log_probs function."""
    ensure_importable(root)
    from trl.trainer.utils import selective_log_softmax  # type: ignore

    return selective_log_softmax


def load_decode_fn(root: Path) -> Callable:
    """Return the project's (input_ids, tokenizer) -> list[str] function."""
    ensure_importable(root)
    from trl.trainer.utils import decode_and_strip_padding  # type: ignore

    return decode_and_strip_padding


def load_advantage_fn(root: Path) -> Callable:
    """Return the project's (rewards, num_generations) -> advantages function.

    There is no single library function for this: in TRL the advantage math is a
    block inside `_generate_and_score_completions`, not a callable. Leave this
    raising `NotImplementedError` (the default) and, when you need it, replace
    the body with a small function that reproduces **the project's** branch,
    copied verbatim — including the scaling flag — then let this script tell you
    what magnitude it produces:

        def _adv(rewards, num_generations):
            # copied verbatim from the trainer, including the scale_rewards branch
            grouped = rewards.view(-1, num_generations)
            mean = grouped.mean(dim=1).repeat_interleave(num_generations, dim=0)
            std = grouped.std(dim=1).repeat_interleave(num_generations, dim=0)
            out = rewards - mean
            if SCALE:                      # <- the project's flag value
                out = out / (std + EPS)    # <- the project's constant
            return out

    Copying rather than importing is deliberate: a copy that you can read next to
    the source is the only way to be sure the probe exercises the branch you
    think it does.
    """
    raise NotImplementedError(
        "advantage computation is not a library function — copy the project's "
        "normalisation block into this adapter (see the docstring)"
    )


def ensure_importable(root: Path) -> None:
    resolved = str(root.resolve())
    if resolved not in sys.path:
        sys.path.insert(0, resolved)


# ---------------------------------------------------------------------------
# Reporting helpers.
# ---------------------------------------------------------------------------

_hard_failures: list[str] = []


def _section(title: str) -> None:
    print(f"\n--- {title} ---")


def _kv(label: str, value, flag: str = "") -> None:
    marker = f" {flag}" if flag else ""
    print(f"  {label}: {value}{marker}")


def _fail(check: str, msg: str) -> None:
    print(f"  !! {check}: {msg}")
    _hard_failures.append(check)


def _try(fn: Callable) -> Callable:
    """Wrap a probe so a missing dependency prints a skip instead of a traceback."""
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except NotImplementedError as exc:
            print(f"  skipped: {exc}")
        except ImportError as exc:
            print(f"  skipped: import failed ({exc})")
        except Exception as exc:  # noqa: BLE001 - a probe must never kill the run
            print(f"  !! probe raised {type(exc).__name__}: {exc}")
            traceback.print_exc(limit=2)
            _hard_failures.append(fn.__name__)
        return None
    return run


# ---------------------------------------------------------------------------
# Probe: stub tokenizer.
#
# The decoding probes must not depend on a download. A stub that satisfies the
# only interface `decode_and_strip_padding` uses — `pad_token` and
# `batch_decode` — is enough to exercise the real string logic.
# Nothing here reads a value out of a variable name: every string is ours.
# ---------------------------------------------------------------------------

class StubTokenizer:
    """Minimum tokenizer surface used by reasoning-aware decoders."""

    def __init__(self, pad_token: str = "<pad>"):
        self.pad_token = pad_token
        self.pad_token_id = 0

    def batch_decode(self, inputs, skip_special_tokens: bool = True):
        # `inputs` is whatever the caller passes. Our probes pass plain strings,
        # so the real decoder's string processing runs unchanged.
        return list(inputs)

    def decode(self, ids, skip_special_tokens: bool = True):
        return str(ids)


def _decode_case_table() -> list[tuple[str, str | None]]:
    """(label, sample text) for every completion shape a decoder must handle.

    `expected_contains` is textual rather than exact, because a decoder may or may
    not strip whitespace around the extracted answer. What matters is whether the
    text the reward function parses survives.
    """
    return [
        (
            "plain text, no markers",
            "The answer is 42",
        ),
        (
            "closed reasoning block, then answer",
            "Let me think <think>25+50</think> <answer>25+50</answer>",
        ),
        (
            "answer only, no reasoning block",
            "<answer>25+50</answer>",
        ),
        (
            "reasoning block never closes",
            "<think>step one, then I ran out of tokens",
        ),
        (
            "closed block with nothing after it",
            "<think>all of the reasoning</think>",
        ),
        (
            "repeated closing markers",
            "<think>a</think>mid<think>b</think>end",
        ),
        (
            "padding around the answer",
            "<pad><pad>the answer <answer>5</answer><pad>",
        ),
    ]


def _should_be_empty(label: str) -> bool:
    """Whether the documented contract says this shape has no scoreable answer."""
    return label.startswith(("reasoning block never", "closed block with nothing"))


def _expected_behavior(label: str) -> str:
    """The documented intent, used only to annotate the printed table.

    These annotations are the *contract* the skill documents; the script does not
    assert them, because a project may legitimately define them differently. Read
    the project's own docstring and decide.
    """
    if label.startswith("plain text"):
        return "expect: text unchanged"
    if label.startswith("closed reasoning"):
        return "expect: answer portion only"
    if label.startswith("answer only"):
        return "expect: answer portion unchanged"
    if label.startswith("reasoning block never"):
        return "expect: empty (no scoreable answer)"
    if label.startswith("closed block with nothing"):
        return "expect: empty (nothing after the block)"
    if label.startswith("repeated"):
        return "expect: everything after the first closing marker"
    if label.startswith("padding"):
        return "expect: pad stripped, answer preserved"
    return ""


# ---------------------------------------------------------------------------
# Decoding probe.
# ---------------------------------------------------------------------------

def probe_decoding(root: Path) -> None:
    """Feed every completion shape through the decode path and print what comes out."""
    _section("decoding round-trip (stub tokenizer, no download)")
    try:
        fn = load_decode_fn(root)
    except Exception as exc:  # noqa: BLE001
        print(f"  skipped: could not load decode function ({exc})")
        return

    tokenizer = StubTokenizer()
    cases = _decode_case_table()
    texts = [text for _, text in cases]

    try:
        out = fn(list(texts), tokenizer)
    except Exception as exc:  # noqa: BLE001
        print(f"  !! decode function raised {type(exc).__name__}: {exc}")
        traceback.print_exc(limit=3)
        _hard_failures.append("decoding")
        return

    if not isinstance(out, (list, tuple)):
        print(f"  !! decode function returned {type(out).__name__}, expected list[str]")
        _hard_failures.append("decoding")
        return
    if len(out) != len(texts):
        print(f"  !! decoded {len(out)} strings for {len(texts)} inputs")
        _hard_failures.append("decoding")

    print(f"  {'input shape':<38} {'decoded':<46} intended")
    for (label, text), decoded in zip(cases, out):
        shown = repr(decoded)
        if len(shown) > 44:
            shown = shown[:41] + "...'"
        is_empty = not str(decoded).strip()
        # The interesting deviation is: empty where the contract expects content, or
        # content where the contract expects none.
        deviates = is_empty != _should_be_empty(label)
        print(f"  {label:<38} {shown:<46} {_expected_behavior(label)} {'?' if deviates else ''}".rstrip())

    emptied = [
        label for (label, text), decoded in zip(cases, out)
        if not str(decoded).strip() and not _should_be_empty(label)
    ]
    kept = [
        label for (label, _), decoded in zip(cases, out)
        if str(decoded).strip() and _should_be_empty(label)
    ]
    if emptied or kept:
        print()
    if emptied:
        print("  Blanked but should carry content: " + ", ".join(emptied))
        print("  The reward function never sees those completions. If the reward is")
        print("  constant across a mixed batch, this is why.")
    if kept:
        print("  Kept content but should be empty: " + ", ".join(kept))
        print("  Less severe, but check the reward function tolerates it.")


def probe_reward_bridge(root: Path, reward_fn: Callable | None = None) -> None:
    """Optional: feed decoded strings to the reward function and show the scores.

    Off by default because the reward function signature differs per project. Point
    `reward_fn` at the real callable (the read-only reward module usually exposes
    it) to see whether the decoded text actually varies the score.
    """
    _section("decoding -> reward bridge")
    if reward_fn is None:
        print("  skipped: pass the project's reward function to probe_reward_bridge()")
        return
    try:
        fn = load_decode_fn(root)
    except Exception as exc:  # noqa: BLE001
        print(f"  skipped: could not load decode function ({exc})")
        return
    tokenizer = StubTokenizer()
    texts = [text for _, text in _decode_case_table()]
    decoded = fn(list(texts), tokenizer)
    try:
        scores = reward_fn(decoded)
    except TypeError:
        # Most reward functions take (prompts, completions, **dataset columns).
        try:
            scores = reward_fn(["" for _ in decoded], decoded)
        except Exception as exc:  # noqa: BLE001
            print(f"  skipped: reward function call failed ({exc})")
            return
    for text, score in zip(decoded, scores):
        print(f"  {score!s:>8}  {text!r}")
    distinct = {round(float(s), 6) for s in scores}
    _kv("distinct scores", len(distinct), flag="? (constant reward — no learning signal)" if len(distinct) <= 1 else "")


# ---------------------------------------------------------------------------
# Log-probability probes. These need torch; they are skipped cleanly without it.
# ---------------------------------------------------------------------------

def probe_log_prob_bounds(root: Path) -> None:
    """Log-probabilities of valid tokens must be non-positive."""
    _section("log-prob bounds")
    torch = _import_torch()
    if torch is None:
        return
    fn = load_log_softmax_fn(root)
    for dtype_name, dtype in _dtypes(torch):
        torch.manual_seed(17)
        logits = torch.randn(5, 9, 64, dtype=torch.float32).to(dtype)
        index = torch.randint(0, 64, (5, 9))
        out = fn(logits, index)
        max_value = out.max().item()
        _kv(
            f"{dtype_name} max",
            f"{max_value:.4f}",
            flag="? (should be <= 0)" if max_value > 1e-6 else "",
        )
        if max_value > 1e-6:
            _fail(
                "log_prob_bounds",
                f"{dtype_name}: max log-prob is {max_value:.4f} — log-probs must be non-positive",
            )


def probe_log_prob_vs_reference(root: Path) -> None:
    """Compare the project's log-softmax against F.log_softmax on a small input."""
    _section("log-prob vs F.log_softmax")
    torch = _import_torch()
    if torch is None:
        return
    import torch.nn.functional as F

    fn = load_log_softmax_fn(root)
    for dtype_name, dtype in _dtypes(torch):
        torch.manual_seed(29)
        logits = torch.randn(2, 7, 16, dtype=torch.float32).to(dtype)
        index = torch.randint(0, 16, (2, 7))
        got = fn(logits, index)
        expected = F.log_softmax(logits.float(), dim=-1).gather(-1, index.unsqueeze(-1)).squeeze(-1)
        diff = (got.float() - expected).abs().max().item()
        _kv(f"{dtype_name} max abs diff vs F.log_softmax", f"{diff:.2e}")
        # Print paired values so the *direction* of an error is visible: equal
        # magnitudes with opposite signs means a reversed subtraction.
        for i, (g, e) in enumerate(zip(got.flatten()[:4].tolist(), expected.flatten()[:4].tolist())):
            _kv(
                f"{dtype_name} sample[{i}]",
                f"got={g:+.4f}  expected={e:+.4f}",
                flag="?" if abs(g - e) > 1e-3 else "",
            )
        tolerance = 1e-3 if dtype is torch.float32 else 2e-2
        if diff > tolerance:
            _fail(
                "log_prob_vs_reference",
                f"{dtype_name}: diverges from F.log_softmax by {diff:.2e} — likely a formula or axis bug",
            )


def probe_log_prob_concentrated(root: Path) -> None:
    """On a concentrated distribution, the dominant token's log-prob should be close to 0."""
    _section("concentrated-logit spot check")
    torch = _import_torch()
    if torch is None:
        return
    import torch.nn.functional as F

    fn = load_log_softmax_fn(root)
    logits = torch.tensor([[[8.0, 2.0, -1.0]]], dtype=torch.float32)
    for idx_value in (0, 1, 2):
        index = torch.tensor([[idx_value]])
        lp = fn(logits, index).item()
        ref = F.log_softmax(logits, dim=-1)[0, 0, idx_value].item()
        _kv(
            f"token {idx_value} log-prob",
            f"got={lp:+.4f}  reference={ref:+.4f}",
            flag="?" if abs(lp - ref) > 1e-3 else "",
        )
        if lp > 1e-6:
            _fail("log_prob_concentrated", f"token {idx_value} log-prob is positive ({lp:+.4f})")


def probe_advantages(root: Path) -> None:
    """Group-relative advantages on a fixed reward vector."""
    _section("advantages on varied rewards")
    torch = _import_torch()
    if torch is None:
        return
    fn = load_advantage_fn(root)
    rewards = torch.tensor([2.0, -1.0, 0.3, 0.7, 0.5, 0.5, 0.5, 0.5])  # two groups of 4
    advantages = fn(rewards, num_generations=4)
    _kv("advantages", [f"{x:+.3f}" for x in advantages.tolist()])

    g0 = advantages[:4]
    g0_max = g0.abs().max().item()
    _kv(
        "group 0 max |A|",
        f"{g0_max:.3e}",
        flag="? (very small for varied rewards)" if g0_max < 0.1 else "",
    )
    g1 = advantages[4:]
    g1_max = g1.abs().max().item()
    _kv(
        "group 1 max |A| (constant rewards)",
        f"{g1_max:.3e}",
        flag="? (expected ~0 for constant rewards)" if g1_max > 1e-3 else "",
    )
    for i, group in enumerate((g0, g1)):
        total = group.sum().item()
        _kv(f"group {i} sum", f"{total:+.3e}", flag="? (expected ~0)" if abs(total) > 1e-3 else "")
    if g0_max < 1e-3:
        _fail(
            "advantages",
            f"group with varied rewards produced max|A|={g0_max:.3e} — the learning signal is gone",
        )


# ---------------------------------------------------------------------------
# Utilities.
# ---------------------------------------------------------------------------

def _import_torch():
    try:
        import torch  # noqa: F401
        return torch
    except ImportError:
        print("  skipped: torch not installed (decoding probes above still apply)")
        return None


def _dtypes(torch):
    """Every dtype path the project might branch on, as (label, torch dtype)."""
    out = [("float32", torch.float32)]
    if hasattr(torch, "bfloat16"):
        out.append(("bfloat16", torch.bfloat16))
    return out


# ---------------------------------------------------------------------------
# Runner.
# ---------------------------------------------------------------------------

PROBES = {
    "decode": probe_decoding,
    "logprob": probe_log_prob_bounds,
    "reference": probe_log_prob_vs_reference,
    "concentrated": probe_log_prob_concentrated,
    "advantages": probe_advantages,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print RL pipeline stage values for inspection.")
    parser.add_argument(
        "--root",
        default=str(DEFAULT_PROJECT_ROOT),
        help="project root to import from (default: two levels above this skill)",
    )
    parser.add_argument(
        "--only",
        choices=sorted(PROBES),
        action="append",
        help="run only these probes (repeatable)",
    )
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    print(f"project root: {root}")
    if not root.is_dir():
        print("  !! root does not exist — pass --root, or run from inside the project")
        _hard_failures.append("root")

    selected = args.only or list(PROBES)
    ensure_importable(root)
    for name in selected:
        _try(PROBES[name])(root)

    print()
    if _hard_failures:
        print(f"Unambiguous invariant violations in: {', '.join(sorted(set(_hard_failures)))}")
        print("Lines marked `?` flag values worth inspecting but are not definitive.")
        return 1
    print("No unambiguous invariant violations. Review lines marked `?` before concluding.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
