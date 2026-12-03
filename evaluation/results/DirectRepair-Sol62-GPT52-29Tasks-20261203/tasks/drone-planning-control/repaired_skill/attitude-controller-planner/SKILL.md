---
name: attitude-controller-planner
description: Use for a simulated quadrotor's inner control loop: gravity-compensated acceleration to a consistent thrust/attitude reference, body rate references, and attitude PID feedback.
---

# Attitude planner and PID

The runnable implementation is in `position-controller-trajectory-planner/scripts/quadrotor.py`; use it with that skill's batch runner. Use the following conventions if adapting it.

## Map world acceleration to thrust and attitude

Assume world `+z` up, thrust along body `+z`, and `R=Rz(ψ)Ry(θ)Rx(φ)`. Build `f=a_cmd+[0,0,g]`. For the chosen yaw `ψ`, let

```
X = cos(ψ)*f_x + sin(ψ)*f_y
Y = -sin(ψ)*f_x + cos(ψ)*f_y
Z = f_z
B = hypot(X, Z)
φ = atan2(-Y, B)
θ = atan2(X, Z)
F = mass * ||f||₂
```

For upright flight `Z>0`, these angles at yaw `ψ` give `R[:,2]=f/||f||`. This respects both vertical acceleration and tilt; the small-angle formulas are good **sign checks**, not the exact inverse for combined 3D moves. Don't take roll/pitch from a rotation built by projecting a heading vector and then replace the extracted yaw: that changes the thrust direction. Bound/guard invalid specific force in the controller and detect departure from the Euler chart rather than passing NaNs to the mixer. The supplied commands have no yaw request; use a fixed planned yaw of zero.

## Track a moving attitude, not a succession of static angles

Always provide desired roll/pitch rates on lateral moves. Otherwise derivative feedback damps the intended rotation, and increasing both P and D may do little to reduce the tracking lag. A rapid lateral trajectory can violate the per-sample position budget **midflight**, even with a small terminal error. In particular, changing vertical thrust alone does not fix that failure. Use smooth acceleration or jerk at endpoints *and* rate feedforward.

For constant yaw zero and nominal specific force `f=(X,Y,Z)`, differentiate with jerk `(dX,dY,dZ)`:

```
dB = (X*dX + Z*dZ) / B
φdot = (-B*dY + Y*dB) / (B²+Y²)
θdot = (Z*dX - X*dZ) / B²
```

For general yaw, also differentiate the yaw rotation if computing analytic rates. The target after arrival is level with zero rates. The inner-loop reference is the tilt from the **feedback-corrected** acceleration. Use the analytic nominal Euler rate plus a finite difference of the change to the nominal angles (wrap the difference if angles cross a branch cut) (or a well-conditioned derivative of the full command). Do not use the nominal rate alone as if the outer loop never changes the angle. Initialize rate history per run; don't introduce a `1/dt` kick from an uninitialized angle. Plot and save the nominal reference, not the corrected reference.

## PID and coordinate consistency

Compute wrapped Euler angle error `e=wrap(angles_cmd−angles)` and rate error in matching coordinates. For stored body rates `(p,q,r)`, `ψdot=(sin(φ)q+cos(φ)r)/cos(θ)`, `φdot=p+sin(θ)ψdot`, `θdot=cos(φ)q−sin(φ)r`. The inverse maps Euler rates to body rates:

```
p = φdot − sin(θ)*ψdot
q = cos(φ)*θdot + sin(φ)*cos(θ)*ψdot
r = -sin(φ)*θdot + cos(φ)*cos(θ)*ψdot
```

For the inner PID, use `u=kp_att*e+ki_att*integral+kd_att*(Euler_rate_cmd−Euler_rate_actual)`. Map this feedback correction into body coordinates using the current angle rate map; add nominal body angular-acceleration feedforward and the gyroscopic term `ω×(Iω)` when computing moments `M`. Use axis-wise gain vectors, and freshly allocated integral and previous-angle state. Bound the integral contribution and stop integration while the actuator saturates. Select gains based on full closed-loop simulations; too much D with finite motor lag can also cause oscillation. If an ideal-inner-loop diagnostic tracks well and the real run doesn't, inspect rate tracking and motor authority rather than outputting the diagnostic traces.
