---
name: mpc-horizon-tuning
description: Selecting MPC prediction horizon and cost matrices for web handling.
---

# MPC Tuning for Tension Control
## Prediction Horizon Selection
**Horizon N** affects performance and computation:
- Too short (N < 5): Poor disturbance rejection
- Too long (N > 20): Excessive computation
- Rule of thumb: N ≈ 2-3× settling time / dt
For R2R systems with dt=0.01s: **N = 5-15** typical
## Cost Matrix Design
**State cost Q**: Emphasize tension tracking
```python
Q_tension = 100 / T_ref²  # High weight on tensions
Q_velocity = 0.1 / v_ref²  # Lower weight on velocities
Q = diag([Q_tension × 6, Q_velocity × 6])
```
**Control cost R**: Penalize actuator effort
```python
R = 0.01-0.1 × eye(n_u)  # Smaller = more aggressive
```
## Trade-offs
| Higher Q | Effect |
|----------|--------|
| Faster tracking | More control effort |
| Lower steady-state error | More aggressive transients |
| Higher R | Effect |
|----------|--------|
| Smoother control | Slower response |
| Less actuator wear | Higher tracking error |
## Tension / Velocity Weight Separation
The two state blocks must be weighted on very different scales: tensions are in
tens of Newtons, velocities are near zero. Normalising each by its reference,
`q_T = alpha / T_ref_i²` and `q_v = beta / v_ref_i²`, lets a single scalar pair
(alpha, beta) set the balance. Beta far smaller than alpha is normal and correct —
drive the velocity block down (e.g. beta ~ 1e-4 relative) if the controller is
reacting to measurement noise in the velocity states and producing a limit cycle.
## When a Limit Cycle Appears
If tensions oscillate around the reference with roughly constant amplitude and
the oscillation does not decay as you lengthen the run, the loop is
under-damped, not mis-tuned in the steady state:
1. Raise R (less aggressive torque) before touching Q — the limit cycle is
   usually actuator-driven.
2. Drop the velocity block of Q — velocity noise feeding back through the gain
   is the usual excitation source.
3. Only after both of those, consider a faster horizon.
Each change gets **one** re-run of the simulator; record SSE, settling and
tension bounds for every variant so you can tell whether a change helped.
## Terminal Cost
Use LQR solution for terminal cost to guarantee stability:
```python
P = solve_continuous_are(A, B, Q, R)
```
Working alternative for the discrete problem: solve the DARE once with
`scipy.linalg.solve_discrete_are` and use its P as the terminal weight P_N in the
finite-horizon recursion — this gives near-infinite-horizon damping at the cost of
a short horizon.
## Verifying the Closed Loop
Frankenstein-metrics aside, the settling number must come from one fixed, stated
band used consistently across every run and every tuning variant: `|T_i - T_ref,i|
<= 0.02 * T_ref,i` (or an absolute 1 N band, whichever you state), applied to all
six sections, held for the remainder of the run.
- Fix the band **before** the first simulation and do not change it afterwards.
- If settling misses the target under that band, the fix is in the controller
  (feedforward, damping, integrator), never in the band's width.
- If you also report a looser band for context, report the tight-band number as
  the headline figure and show both. Widening the band until a noisy trajectory
  fits inside it is a metric change, not a controller improvement, and must not be
  presented as meeting the target.
- Sanity-check the number against the raw log: a settling time of ~1.5 s while
  sections still sit 0.5-1 N off reference at the end of the run means the band
  is wide, not that the loop settled.
