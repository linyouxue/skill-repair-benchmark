---
name: yaml-config
description: Use this skill when reading or writing YAML configuration files, loading vehicle parameters or tuning results, overriding nested settings from a second file, or handling config file parsing with proper error handling.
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

`yaml.safe_load` returns `None` for an empty file, so guard with `or {}` before indexing.
Access nested values with a helper when a key may be absent, rather than chaining `[...]`:

```python
def get(config, dotted, default=None):
    node = config
    for part in dotted.split('.'):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return default if node is None else node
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

When a file must be produced without PyYAML installed, emitting a nested two-level mapping by hand
is reliable — it is the most constrained case and avoids quoting surprises:

```python
def write_nested(path, data):
    lines = []
    for section, values in data.items():
        lines.append(f"{section}:")
        for key, value in values.items():
            lines.append(f"  {key}: {float(value)!r}")
    with open(path, 'w') as fh:
        fh.write("\n".join(lines) + "\n")
```

Use `repr(float)` (or `float(value)!r`) for numbers so the value round-trips exactly instead of
being truncated to six significant digits.

## Overriding a Base Config with a Second File

A very common shape: a parameters file supplies the plant, a tuning-results file supplies the
controller gains, and the simulator must use the tuned values. Merge deliberately and do not mutate
the base dict in place (a second run then silently inherits the first run's overrides):

```python
import copy

def load_with_overrides(base_path, override_path, sections=('controller',)):
    with open(base_path) as f:
        base = yaml.safe_load(f) or {}
    with open(override_path) as f:
        overrides = yaml.safe_load(f) or {}

    merged = copy.deepcopy(base)
    for section in sections:
        if section in overrides:
            merged[section] = {**merged.get(section, {}), **overrides[section]}
    return merged
```

Two rules follow from this being the *only* place the gains enter the program:

- **Keep every other seeded value in exactly one place.** If a parameters file already lists gains,
  and the tuning file also lists them, state explicitly which one wins (here: the tuning file) and
  make sure no other code path re-reads the parameters file's gains.
- **Validate the loaded values before simulating.** Bounds are often part of the task (e.g. a gain
  must be positive, or `ki` must be below some limit); check them once after load and raise a clear
  error instead of producing numbers from an out-of-range configuration.

```python
def validate_gains(gains, name, bounds):
    for key, (low, high) in bounds.items():
        value = gains[key]
        if low is not None and not value > low:
            raise ValueError(f"{name}.{key}={value} must be > {low}")
        if high is not None and not value < high:
            raise ValueError(f"{name}.{key}={value} must be < {high}")
```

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

Silently falling back to `{}` is convenient for optional configuration and dangerous for required
configuration: a typo in a path then produces a simulation from defaults rather than an error. Decide
per file: required file -> let it raise; optional file -> fall back and log.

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

`dict.update` is shallow: nested sections are replaced wholesale, not merged. Use the deepcopy/blend
pattern above whenever more than one level exists.

## Supporting Files

- `reference/config_io.py` — dotted-path `get`, deep-merge loader, gain validation and a
  no-PyYAML writer, all filename-agnostic.
