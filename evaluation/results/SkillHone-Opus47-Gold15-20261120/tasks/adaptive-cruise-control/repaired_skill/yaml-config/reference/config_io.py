"""Config loading helpers: dotted access, deep merge, validation, and a no-PyYAML writer.

Works with PyYAML when it is installed and falls back to the hand-written writer for the
simple nested form (``section:\\n  key: value``) that parameter/tuning files normally use.
"""

import copy


def load(path):
    """Load a YAML file (PyYAML) and return a dict; empty file -> {}."""
    import yaml  # imported lazily so the rest of the module works without it

    with open(path, "r") as fh:
        return yaml.safe_load(fh) or {}


def get(config, dotted, default=None):
    """Fetch a nested value by dotted path, or ``default`` when absent."""
    node = config
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return default if node is None else node


def deep_merge(base, overrides):
    """Recursively merge ``overrides`` into a copy of ``base`` (base is not mutated)."""
    merged = copy.deepcopy(base)
    for key, value in (overrides or {}).items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def load_with_overrides(base_path, override_path, sections=None):
    """Load ``base_path`` and blend ``override_path`` over it.

    ``sections`` limits the override to named top-level sections; ``None`` blends everything.
    """
    base = load(base_path)
    overrides = load(override_path)
    if sections is None:
        return deep_merge(base, overrides)
    result = copy.deepcopy(base)
    for section in sections:
        if section in overrides:
            result[section] = deep_merge(result.get(section, {}), overrides[section])
    return result


def validate_gains(gains, name, bounds):
    """Raise ``ValueError`` when a gain is outside its ``(low, high)`` bounds.

    Bounds are exclusive; pass ``None`` for an unbounded side.
    """
    for key, (low, high) in bounds.items():
        value = gains[key]
        if low is not None and not value > low:
            raise ValueError(f"{name}.{key}={value} must be > {low}")
        if high is not None and not value < high:
            raise ValueError(f"{name}.{key}={value} must be < {high}")
    return gains


def write_nested(path, data):
    """Write a two-level nested mapping without PyYAML.

    ``data`` looks like ``{'section': {'key': 1.5}}``; numbers are written with ``repr`` so
    they round-trip exactly.
    """
    lines = []
    for section, values in data.items():
        if isinstance(values, dict):
            lines.append(f"{section}:")
            for key, value in values.items():
                lines.append(f"  {key}: {_scalar(value)}")
        else:
            lines.append(f"{section}: {_scalar(values)}")
    with open(path, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    return path


def _scalar(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, int):
        return str(value)
    if value is None:
        return "null"
    return str(value)
