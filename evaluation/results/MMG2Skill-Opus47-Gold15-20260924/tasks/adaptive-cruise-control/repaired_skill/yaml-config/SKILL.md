---
name: yaml-config
description: Use this skill when reading or writing YAML configuration files, loading
  vehicle parameters or tuned gains, and handling config file parsing with proper
  error handling.
---

# YAML Configuration Files
## Reading YAML
Always use `safe_load` to prevent code execution vulnerabilities:
```python
import yaml
with open('config.yaml', 'r') as f:
    config = yaml.safe_load(f)
value = config['section']['key']
```
## Writing YAML
```python
import yaml
data = {
    'settings': {
        'param1': 1.5,
        'param2': 0.1
    }
}
with open('output.yaml', 'w') as f:
    yaml.dump(data, f, default_flow_style=False, sort_keys=False)
```
## Options
- `default_flow_style=False`: Use block style (readable)
- `sort_keys=False`: Preserve insertion order
- `allow_unicode=True`: Support unicode characters
## Tuned Gains File
`tuning_results.yaml` is the single source of truth for gains — the simulation must load it at runtime and never tune:
```yaml
pid_speed:
  kp: 2.0
  ki: 0.0
  kd: 0.0
pid_distance:
  kp: 0.2
  ki: 0.1
  kd: 0.1
```
Write it with `sort_keys=False` so the block order matches the spec. In `simulation.py`:
```python
with open('tuning_results.yaml') as f:
    tuned = yaml.safe_load(f)
pid_speed = PIDController(**tuned['pid_speed'])
pid_distance = PIDController(**tuned['pid_distance'])
```
No grid search, no `tune()` call, no fallback constants in the simulation path — a stray default gain silently overrides the YAML and fails the "loads from file" requirement. Keep any search loop in a separate `tune.py`.
## Error Handling
```python
import yaml
try:
    with open('config.yaml', 'r') as f:
        config = yaml.safe_load(f)
except FileNotFoundError:
    config = {}
except yaml.YAMLError as e:
    print(f"YAML parse error: {e}")
    config = {}
```
## Optional Config Loading
```python
import os
import yaml
def load_config(filepath, defaults=None):
    """Load config file, return defaults if missing."""
    if defaults is None:
        defaults = {}
    if not os.path.exists(filepath):
        return defaults
    with open(filepath, 'r') as f:
        loaded = yaml.safe_load(f) or {}
    result = defaults.copy()
    result.update(loaded)
    return result
```
