---
name: plot-quadrotor
description: Use to save desired-vs-actual, instantaneous error, and cumulative absolute error PNGs from aligned 15-row quadrotor trajectories.
---

# Generate the three response plots

Use `plot_results` in `position-controller-trajectory-planner/scripts/generate_results.py`, which the batch runner calls once per command using the saved winning run. Use a headless Matplotlib backend (Agg), and free each figure after writing. Don't generate plots during gain trials.

Inputs are matching finite `(15, max_iter)` desired/actual matrices and `t[k]=k/sample_rate` from the simulation, including the terminal sample. Slice consecutive groups of 3 rows: world position [m], world velocity [m/s], ZYX Euler angles [rad], body rates [rad/s], world acceleration [m/s²]. Never transpose the saved arrays to make the plot easier. Use the same attitude and rate convention for both traces.

| Relative path in a command result folder | Contents |
|---|---|
| `plots/desired_vs_actual.png` | Reference and integrated actual traces in distinguishable styles, with legend. |
| `plots/errors.png` | Signed sample-wise `actual−planned`, in original units. |
| `plots/cumulative_errors.png` | Time integral of absolute error for each component, starting from zero. |

Use five rows of three panels, labelled by quantity and unit, with a shared time axis in seconds. Compute cumulative error by trapezoidal integration of `abs(error)` using `diff(time)`, not an unscaled sample sum. Pass the output directory from the batch runner rather than hardcoding a command ID. Explicitly check each PNG can be decoded in the read-back verifier. Check every command stem against its own folder; a figure from another command or from a diagnostic run is not a substitute.
