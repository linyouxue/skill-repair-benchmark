"""Read the two submitted text files as static documentation."""
import re

IDENT = r"[A-Za-z_][A-Za-z_0-9$]*"
ARCH = {"x86_64": "amd64", "i386": "386"}
INTEGER_TYPES = ("int8", "int16", "int32", "int64", "intptr")
BOOL_ALIASES = {"bool" + t[3:]: t + "[0:1]" for t in INTEGER_TYPES}
TYPED_FLAGS = {f"flags[{t}]" for t in INTEGER_TYPES}

# Parentheses in quoted literals belong to the argument. A trailing attribute
# list belongs to the declaration, outside the arguments being graded.
TYPE_TOKEN = rf"{IDENT}(?:\[[^\[\]()\n]+\])?"
CALL = re.compile(
    rf"ioctl\${IDENT}\s*\("
    r'(?P<args>(?:[^()"`]|"(?:\\.|[^"\\])*"|`[^`]*`)*)\)'
    rf"(?:\s+{TYPE_TOKEN})?"
    rf"(?:\s*\(\s*{TYPE_TOKEN}(?:\s*,\s*{TYPE_TOKEN})*\s*\))?"
)


def lines(path):
    try:
        return [line.partition("#")[0].strip() for line in path.read_text(encoding="utf-8-sig").splitlines()]
    except (OSError, UnicodeError):
        return []


def split_args(text):
    """Split a comma list without splitting a nested type's arguments."""
    fields = []
    start = depth = 0
    for pos, char in enumerate(text):
        if char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth < 0:
                return []
        elif char == "," and depth == 0:
            fields.append(text[start:pos].strip())
            start = pos + 1
    return [] if depth else fields + [text[start:].strip()]


def resolve(expr, aliases):
    seen = set()
    while expr in aliases:
        if expr in seen or aliases[expr] is None:
            return ""
        seen.add(expr)
        expr = aliases[expr]
    return expr


def signature(expr, aliases):
    if expr is None:
        return "none", "none"
    expr = resolve(expr, aliases)
    direction = "value"
    pointer = re.fullmatch(r"ptr\[(.*)\]", expr)
    if pointer:
        args = split_args(pointer[1])
        if len(args) != 2 or args[0] not in ("in", "out", "inout"):
            return "", ""
        direction, expr = args[0], resolve(args[1], aliases)
    expr = BOOL_ALIASES.get(expr, expr)
    if re.fullmatch(r"intptr\[(?:0+|0[xX]0+):(?:0*1|0[xX]0*1)\]", expr):
        return direction, "bool"
    atom = expr.partition("[")[0]
    if atom in INTEGER_TYPES and re.fullmatch(atom+r"(?:\[[^\[\]]+\])?", expr):
        return direction, {"intptr": "word"}.get(atom, atom)
    if expr == "string" or re.fullmatch(r"string\[.+\]", expr):
        return direction, "cstring"
    flags = re.fullmatch(rf"flags\[{IDENT}(?:,({IDENT}))?\]", expr)
    if flags:
        if flags[1] is None:
            return direction, "bitmask"
        storage = resolve(flags[1], aliases)
        if storage in INTEGER_TYPES:
            return direction, f"flags[{storage}]"
        return direction, ""
    length = r"(?:0[xX][0-9a-fA-F]{1,16}|[0-9]{1,20})"
    arr = re.fullmatch(rf"array\[({IDENT}),({length})(?::({length}))?\]", expr)
    if arr and resolve(arr[1], aliases) == "int8":
        bounds = [int(s, 16 if s.lower().startswith("0x") else 10) for s in arr.groups()[1:] if s]
        if bounds[0] == bounds[-1]:
            return direction, f"bytes[{bounds[0]}]"
    return (direction, "struct "+expr) if re.fullmatch(IDENT, expr) else ("", "")


def declarations(path):
    content = lines(path)
    aliases = {}
    for line in content:
        match = re.fullmatch(rf"type\s+({IDENT})\s+(.+)", line)
        if match:
            name, expr = match.groups()
            aliases[name] = None if name in aliases else re.sub(r"\s+", "", expr)
    rows = []
    for line in content:
        match = CALL.fullmatch(line)
        if not match:
            continue
        fields = [re.fullmatch(rf"{IDENT}\s+(.+)", field) for field in split_args(match["args"])]
        if len(fields) not in (2, 3) or not all(fields):
            continue
        types = [re.sub(r"\s+", "", f[1]) for f in fields]
        cmd = re.fullmatch(rf"const\[({IDENT})\]", resolve(types[1], aliases))
        if cmd:
            direction, param = signature(types[2] if len(types) == 3 else None, aliases)
            rows.append({"name": cmd[1], "direction": direction, "type": param})
    return {"interfaces": rows}


def constants(path, requested):
    assignments = []
    for line in lines(path):
        key, sep, rhs = line.partition("=")
        if sep:
            assignments.append((key.strip(), rhs.strip()))
    headers = [rhs for key, rhs in assignments if key == "arches"]
    if len(headers) != 1:
        return []
    available = [ARCH.get(a.strip(), a.strip()) for a in headers[0].split(",")]
    rows = []
    for key, rhs in assignments:
        if key == "arches":
            continue
        defaults, overrides = [], {}
        for term in rhs.split(","):
            *names, value = (part.strip() for part in term.split(":"))
            if names:
                for name in names:
                    overrides.setdefault(ARCH.get(name, name), []).append(value)
            else:
                defaults.append(value)
        for arch in requested:
            if available.count(arch) != 1:
                continue
            vals = overrides.get(arch, defaults)
            rows.append({"name": key, "arch": arch, "value": vals[0] if len(vals) == 1 else None})
    return rows
