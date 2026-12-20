# Timebase-safe smoothing before emitting timestamps

Read this when you smooth/aggregate a time series (energy, probabilities, activity flags) and then convert indices back into timestamps/seconds.

## Core rule

If you will output timestamps derived from indices, you must keep a **stable mapping** from index → time.

Common safe choices:
- **Length-preserving smoothing** where output index `t` still refers to original time `t`.
- **Length-shrinking smoothing** (e.g., convolution `mode="valid"`) *only if* you apply a correct offset (and document whether the window is trailing or centered).

## Runnable reference implementation (Python)

```python
import numpy as np


def centered_moving_average(x: np.ndarray, window: int) -> np.ndarray:
    """Length-preserving centered moving average with edge padding."""
    x = np.asarray(x, dtype=float)
    if window <= 1 or len(x) == 0:
        return x
    if window > len(x):
        return np.full_like(x, float(np.mean(x)))

    kernel = np.ones(window, dtype=float) / window
    pad_left = window // 2
    pad_right = window - 1 - pad_left  # defines even-window semantics
    x_pad = np.pad(x, (pad_left, pad_right), mode="edge")
    return np.convolve(x_pad, kernel, mode="valid")


def first_crossing_time(smoothed: np.ndarray, threshold: float) -> int:
    for t, v in enumerate(smoothed):
        if v > threshold:
            return int(t)
    return 0


# Synthetic check: step at T should be detected at (about) T
T = 10
x = np.r_[np.zeros(T), np.ones(30)]
sm = centered_moving_average(x, window=5)
assert len(sm) == len(x)
assert first_crossing_time(sm, threshold=0.6) in range(T - 1, T + 2)
```

## Branch: if you *must* use `mode="valid"`

Let `y = convolve(x, window, mode="valid")`.

- If you interpret `y[i]` as the **trailing** mean over `x[i : i+W]` and want a timestamp for the *end* of that window, use `t = i + (W - 1)`.
- If you interpret `y[i]` as a **centered** mean, use `t = i + (W - 1) // 2` for odd `W` (even `W` is inherently ambiguous; pick and document a convention).

## Verification step (required)

1. Create a small synthetic series with a known transition at time `T` (a step, pulse, or ramp).
2. Run your smoothing + detector to produce an emitted time `t_hat`.
3. Check that `t_hat` is within an acceptable tolerance of `T`.

If the check fails:
- If output length differs from input length, either switch to a length-preserving smoother or apply the correct `mode="valid"` offset.
- If even window sizes are involved, enforce odd windows or explicitly encode your chosen even-window alignment.
- Re-run the synthetic check before changing any detector thresholds.
