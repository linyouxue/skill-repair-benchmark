---
name: safety-interlocks
description: Implement safety interlocks and protective mechanisms to prevent equipment damage and ensure safe control system operation, during both open-loop characterization and closed-loop control.
---

# Safety Interlocks for Control Systems

## Overview

Safety interlocks are protective mechanisms that prevent equipment damage and ensure
safe operation. In control systems, the primary risks are output saturation and exceeding
safe operating limits.

## Implementation Pattern

Always check safety conditions BEFORE applying control outputs:

```python
def apply_safety_limits(measurement, command, max_limit, min_limit, max_output, min_output):
    """
    Apply safety checks and return safe command.

    Args:
        measurement: Current sensor reading
        command: Requested control output
        max_limit: Maximum safe measurement value
        min_limit: Minimum safe measurement value
        max_output: Maximum output command
        min_output: Minimum output command

    Returns:
        tuple: (safe_command, safety_triggered)
    """
    safety_triggered = False

    # Over-limit check first - HIGHEST PRIORITY
    if measurement >= max_limit:
        command = min_output            # emergency cutoff
        safety_triggered = True

    # Clamp output to the actuator's valid range
    command = max(min_output, min(max_output, command))

    return command, safety_triggered
```

Note `max_limit` here is a *measurement* limit (e.g. °C), while `max_output` is an
*actuator* limit (e.g. % power). Keep the two namespaces distinct in your code; mixing
them is a classic way to build an interlock that silently never fires.

## Integration with Control Loop

```python
class SafeController:
    def __init__(self, controller, max_limit, min_limit=None,
                 min_output=0.0, max_output=100.0):
        self.controller = controller
        self.max_limit = max_limit
        self.min_limit = min_limit
        self.min_output = min_output
        self.max_output = max_output
        self.safety_events = []

    def compute(self, measurement, dt):
        """Compute safe control output. `dt` is forwarded to the wrapped controller."""
        # Check safety FIRST
        if measurement >= self.max_limit:
            self.safety_events.append({
                "measurement": measurement,
                "action": "emergency_cutoff",
            })
            return self.min_output

        # Normal control - same call signature as the wrapped controller
        output = self.controller.compute(measurement, dt)

        # Clamp to valid range
        return max(self.min_output, min(self.max_output, output))
```

The wrapper's `compute` signature must match the wrapped controller's. If the inner
controller is `compute(measurement, dt)`, the wrapper takes `(measurement, dt)` and
passes both through — calling `self.controller.compute(measurement)` with the argument
dropped raises `TypeError` the moment the loop starts.

## Safety During Open-Loop Testing

During calibration/excitation, safety is especially important because there's no feedback
control:

```python
def run_test_with_safety(system, input_value, duration, dt, max_limit,
                         output_key="output", input_key="input"):
    """Run an open-loop test while monitoring the measurement against a limit."""
    data = []
    current_input = input_value

    for _ in range(int(round(duration / dt))):
        result = system.step(current_input)
        data.append(result)

        # Safety check on the *measurement* field the plant reported
        if result[output_key] >= max_limit:
            current_input = 0.0     # cut input; record the cut as well

    return data
```

Use the plant's actual field names (`temperature`, `output`, ...) rather than assuming a
single convention; a missing key turns the interlock into a `KeyError` inside the loop.

## Logging Safety Events

Always log safety events for analysis. Use current values from the loop — never leave
placeholders:

```python
safety_log = {"limit": max_limit, "events": []}

# inside the loop, with `t` the current time:
if measurement >= max_limit:
    safety_log["events"].append({
        "time": t,
        "measurement": measurement,
        "command_before": command,
        "command_after": min_output,
        "event_type": "limit_exceeded",
    })
```

## Pre-Control Checklist

Before starting any control operation:

1. **Verify the sensor reading is reasonable**
   - Not NaN or infinite
   - Within physical bounds

2. **Check initial conditions**
   - Measurement should be at the expected starting point
   - Output should start at a safe value

3. **Confirm safety limits are configured**
   - Maximum limit threshold set
   - Output clamping enabled

```python
import math

def pre_control_checks(measurement, config):
    """Run pre-control safety verification."""
    assert measurement is not None and math.isfinite(measurement), "Measurement invalid"
    assert config.get("max_limit") is not None, "Safety limit not configured"
    assert config.get("max_output") is not None, "Actuator range not configured"
    return True
```

## Interlocks owned by the plant

Many simulators/plants have their own interlock (they clamp or cut the input internally
when a limit is exceeded). Two consequences:

- **Read back the input the plant actually applied** and log that value; your requested
  input may differ.
- **Treat a triggered interlock as a failed run for identification purposes**: the data
  no longer follow the constant-input step model, so the fit is invalid. Detect it (the
  plant usually exposes a `safety_triggered` flag in its step result) and either reduce
  the excitation level or shorten the test.

## Best Practices

1. **Defense in depth**: Multiple layers of protection (your clamp, your interlock, the
   plant's own).
2. **Fail safe**: When in doubt, reduce output.
3. **Log everything**: Record all safety events with the values that caused them.
4. **Never bypass**: Safety code should not be conditionally disabled.
5. **Test safety**: Verify interlocks work before normal operation, e.g. feed a synthetic
   over-limit measurement and confirm the output is cut.
