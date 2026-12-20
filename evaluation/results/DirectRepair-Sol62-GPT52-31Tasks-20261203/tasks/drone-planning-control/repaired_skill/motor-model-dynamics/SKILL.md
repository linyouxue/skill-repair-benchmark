---
name: motor-model-dynamics
description: Use to simulate the quadrotor plant: rotor allocation and limits, first-order RPM dynamics, and integration of nonlinear motion with consistent attitude and body angular rates.
---

# Motor model and rigid body

The runnable implementation is in `position-controller-trajectory-planner/scripts/quadrotor.py`. Read mass, gravity, arm geometry, coefficients, motor constant, RPM bounds, inertia and sample rate from the provided YAML. Don't mix radians/sec and RPM: the thrust and moment coefficients in this model multiply squared **RPM**.

## Allocate and actuate

For thrust in body `+z`, a rotor at `(x_i,y_i,z_i)` contributes allocation column `[cT, y_i*cT, −x_i*cT, sign_i*cQ]`. Use opposite rotor spin signs on adjacent arms. For the supplied X layout use `(x,y), (−x,y), (−x,−y), (x,−y)`, with `x=d cos(spread)`, `y=d sin(spread)` and yaw signs `−,+,−,+`. A vertical COM offset does not change `r×F` for parallel vertical rotor forces; use the given inertia about the COM. An axis-aligned mixer with zeros in the roll/pitch rows instead describes a plus frame; don't combine it with X-frame geometry. Check equal RPM produces zero moments and that an isolated positive moment has the expected sign.

Precompute the mixer and its inverse. Solve `A @ rpm_squared = [F,Mx,My,Mz]`, clamp negative values before the square root, and clamp the final targets to `[rpm_min,rpm_max]`. Use achieved wrench `A @ (rpm_actual**2)`, not the requested wrench. Hover trim is `sqrt(m*g/(4*cT))`, and it must be inside the RPM range. Initialize each simulation at trim RPM and at the command's initial pose, with no velocity; don't forcibly set the plant to the desired state after initialization.

The first-order motor law is `rpm_dot=km*(rpm_cmd−rpm)`. For a held command, `rpm(t+τ)=rpm_cmd+(rpm(t)−rpm_cmd)*exp(−km*τ)` preserves RPM bounds at every stage. Optional nominal lag compensation: evaluate feasible nominal RPM from the reference wrench; add `(rpm_nom[k+1]−rpm_nom[k])/(1−exp(−km*dt))` to the feedback mixer RPM target before clipping. This is feedforward computed from the *plan*, not a way to set actual RPM; retain the motor lag regardless. Check clipping and avoid integral windup. Collective bounds are `4*cT*rpm_min²` and `4*cT*rpm_max²`, not limits on each moment independently.

## Integrate the plant

Use the state `[p_world(3), v_world(3), Euler_ZYX(3), ω_body(3), rpm(4)]`. The free-flight derivatives are

```
p_world_dot = v_world
v_world_dot = R[:,2]*(F_actual/mass) - [0,0,g]
Euler_dot = EulerRateMap(Euler_ZYX) @ ω_body
ω_body_dot = I⁻¹ (M_actual − ω_body × Iω_body)
```

See the attitude skill for the Euler/body-rate transform; `Euler_dot=ω_body` is only a near-level approximation. Integrate between control samples with a solver such as RK4 (evaluate RPM at beginning, half step, and end using its exact evolution) or RK45 on the coupled state. Don't advance the RPM to end-of-step and then apply that future wrench to the entire step. A simple simulated floor may project a crossing altitude to zero and remove only downward velocity at contact; it must not reset an airborne state onto the plan. Treat this as contact, not as a tracking controller.

At each sample, log all twelve pose/velocity/rate rows and world acceleration computed from actual RPM and tilt (and normal reaction if supported on the floor). Log the initial acceleration from the same plant law. Keep the internal four RPM states out of the exported 15-row matrix. Initialize fresh plant, RPM, and PID history for each gain candidate; same time grid and endpoint for actual and desired arrays.
