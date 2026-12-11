---
name: yaml-config
description: Use this skill when reading or writing YAML configuration files, loading vehicle parameters, or handling config file parsing with proper error handling.
---

# YAML Configuration Files

## Reading YAML

Always use `safe_load` to prevent code execution vulnerabilities:

```python
import yaml

with open('config.yaml', 'r') as f:
    config = yaml.safe_load(f)

# Access nested values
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

A hand-written or hand-edited config carries no provenance: nothing in the file
records which tool computed its values, against which structure, or when. When
a config file is the output of an earlier phase (a tuner, a calibration, a
sweep), regenerate it by re-running that phase rather than patching the file
in place — a patched file cannot be reproduced and survives structural changes
it no longer matches. Discard-by-default is the safe choice: a config whose
producing phase has not been re-run since the last upstream edit is stale.

## Options

- `default_flow_style=False`: Use block style (readable)
- `sort_keys=False`: Preserve insertion order
- `allow_unicode=True`: Support unicode characters

## Error Handling

```python
import yaml

try:
    with open('config.yaml', 'r') as f:
        config = yaml.safe_load(f)
except FileNotFoundError:
    config = {}  # Use defaults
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

    # Merge loaded values over defaults
    result = defaults.copy()
    result.update(loaded)
    return result
```

For a generated config, prefer failing loudly over falling back to defaults: a
missing tuning file that silently resolves to defaults means the downstream
phase runs on values nobody chose, and the output still looks valid.

The artifact consequence is sharper than a wrong number. A permissive load that
lets a later phase run without the config it was supposed to consume produces a
file whose provenance cannot be established — and a downstream artifact present
while its upstream config is absent is *worse* than an absent artifact, because
it certifies a phase that did not legitimately run. A missing file is honest and
the sweep catches it; an unattributable one passes an existence check and reads
as a completed phase. Refuse the load when the path was named by the task, and
let the phase boundary crash.

## Common Pitfalls

- **Carrying a generated config forward by inertia**: a tuning file written
  before the last structural change is stale, and reading it produces a
  simulation whose gains correspond to code that no longer exists. Re-run the
  producing phase and overwrite.
- **Hand-patching a generated value to fit**: editing the YAML to match the
  current structure hides the fact that the producing phase disagrees with it;
  the next regeneration discards the edit and the disagreement returns.
- **Defaulting away a required config**: a fallback that lets a consuming phase
  run without its generated input produces an artifact with no provenance,
  which reads as a completed phase. Fail at the boundary instead, so the
  artifact sweep sees an honest absence.
