---
name: position-controller-trajectory-planner
description: Use when building or running a simulation of natural-language quadrotor commands. Covers smooth acceleration-limited waypoint references, position PID, command-by-command gain tuning, and generation and verification of the requested result files.
---

# Run the simulator first

This skill ships a complete, simulation-only reference implementation in the `scripts/` directory beside this file. Use it instead of rebuilding the pipeline in many edits. Locate that directory in the installed skill bundle (for example, under `/root/.agents/skills/` or `/work/skills/`). The input commands and hardware parameters are read at run time. The scripts require Python 3.10+, NumPy, PyYAML, and Matplotlib (which brings Pillow for PNG verification). Prefer the installed `python3` and check imports before running; `scripts/requirements.txt` lists dependencies for an environment that lacks them.

```sh
# Set S to the actual scripts/ directory in the installed bundle.
python3 "$S/generate_results.py" --params /root/system_params.yaml \
  --commands /root/commands --results /root/results
python3 "$S/verify_results.py" --params /root/system_params.yaml \
  --commands /root/commands --results /root/results --replay
```

The paths shown are the defaults. The generator accepts `--only ID [ID ...]` for a targeted rerun and `--jobs N` to parallelize the batch if CPU resources permit. Check the source command set is nonempty. If using a background process for a long run, wait for it to finish and check its exit code; don't assume that some result directories mean the full batch ran. Do not delete the entire results directory between iterations. On changes to the physics, planner, or tuning, regenerate every affected output. Report the verified command count and any failed IDs rather than claiming success from a subset or from the historical report. If the active executor requires a completion tool, use it only after artifact verification.

For the bundled regression checks, run `(cd "$S" && python3 -m unittest -v)`. These check parsing, endpoint and derivative consistency, acceleration/thrust feasibility, frame conversions, and step-response edge cases. They do not replace running and verifying the input batch.

## Output contract

One `/root/results/<command filename stem>/` per input `.txt`, preserving leading zeros:

- `planned_trajectory.npy`, `actual_trajectory.npy`: finite `(15, max_iter)` arrays on the **same** grid, ordered as position `[x,y,z]`, velocity, ZYX Euler attitude, **body angular velocity** `[p,q,r]`, and world acceleration. Each group occupies three consecutive rows. Save plant simulation results, not an ideal-attitude diagnostic or the tracking reference copied into actual.
- `metrics_3d.json`: exactly `mode`, `RiseTime`, `SettlingTime`, `Overshoot_pct`, `SteadyStateError`. Use the parsed command, the saved actual positions, the commanded final position, and a `0.02` settling threshold. See the `stepinfo-3d` skill.
- `tuning_results.json`: exactly `kp_pos`, `ki_pos`, `kd_pos`, `kp_att`, `ki_att`, `kd_att`, each three floats, **the gains associated with the saved run**.
- `plots/desired_vs_actual.png`, `plots/errors.png`, `plots/cumulative_errors.png`, from the same arrays and time grid as the JSON and NPY files.

## Reference planning

Takeoff, landing, and point-to-point flight are straight path segments with a common scalar phase `u=(t-t0)/T` in `[0,1]`. Hover is constant at the specified height. A rest-to-rest septic profile `s(u)=35u^4−84u^5+70u^6−20u^7` starts and ends with zero velocity, acceleration, and jerk. This is useful because a lateral acceleration jump asks for an impossible attitude jump, and even a jerk jump changes the required angular velocity. A quintic `10u³−15u⁴+6u⁵` is a lower-peak-acceleration alternative if the septic exceeds a limit; it still starts and ends at zero velocity and acceleration. A clamped cubic with nonzero endpoint acceleration is a poor first choice for fast lateral moves.

For `delta=goal−start`, evaluate `p=start+delta*s(u)`, `v=delta*s'(u)/T`, `a=delta*s''(u)/T²`, and jerk `delta*s'''(u)/T³`. For a multi-segment extension, repeat with shared endpoint waypoints, not independent fits followed by a position reset. End the maneuver at the requested time and hold the target after it. Use `t[k]=k/sample_rate` and include the first grid sample at or after `T` (`max_iter=ceil(T*sample_rate)+1`, accounting for round-off of exact ticks). Do not extrapolate the polynomial past the end. Derive roll, pitch and body `p,q,r` from this reference, not from simulated controller corrections.

Use **the YAML limits**, not example magnitudes: `−accel_limit_down <= az <= accel_limit_up` and `hypot(ax,ay) <= accel_limit_horiz`. For each segment check the endpoint and interior extrema of `s''` (roots of `s'''`), plus every saved sample. Check that `mass*||a+[0,0,g]||` fits the collective thrust range; component-wise limits alone do not imply joint feasibility. If no supported smooth profile fits the deadline, report the incompatibility instead of clipping the acceleration row, changing the endpoint, or silently retiming. Rotor torque/rate headroom is checked by simulation, even when the translational reference is feasible.

## Position PID and tuning

Use world-frame `ep=p_ref−p`, `ev=v_ref−v`, and a fresh integral of `ep` for each run. The position PID supplies `a_cmd=a_ref+kp_pos*ep+ki_pos*I+kd_pos*ev`. The attitude planner uses the full `f=a_cmd+[0,0,g]` and collective `mass*||f||`. Using only the vertical component as total collective causes altitude sag when tilted. Bound integral output and prevent windup on saturation. Keep the nominal plan immutable.

Use a deterministic small gain sweep over the outer and inner loops independently; begin with the inner loop faster than the position loop and keep it below the motor bandwidth. Reuse the command reference across candidates but reset all plant, controller, and derivative history each trial. For a perfectly trimmed hover, candidate gains are indistinguishable under nominal conditions; use a separate small fixed initial perturbation to rank them and save the nominal run. Rank candidates that pass *all* the constraints ahead of failing candidates; then use peak tracking, final error, mean tracking, and whether the end actually lies in the settling band. No-entry overshoot is not evidence of good tracking. Never choose gains from a simulation that sets actual attitude equal to the reference.

Before finalizing, reread the saved artifacts for **each input file**, including those that might have failed to produce a directory. Independently compute `max_k ||actual[:3,k]−planned[:3,k]||₂` (not max per-axis, RMS, or final only). Check strict `<0.05 m` peak and final error, strict `<5%` overshoot, finite arrays, correct endpoints and duration, acceleration limits, schemas and all 3 PNGs. `--replay` additionally verifies that the saved gains reproduce the saved dynamics and that the plan comes from the command. Do not substitute a local diagnostic for an official grader result; if the two differ, report them separately.
