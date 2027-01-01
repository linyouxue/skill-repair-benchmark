---
name: syzkaller-build-loop
description: Full build workflow for adding new syscall descriptions to syzkaller
---

# Syzkaller Description Workflow

## Deliverables-first workflow (prevents missing output files)

When a task expects multiple output files (often a `.txt` plus matching `.txt.const` per device), start by writing down a manifest/checklist of *all* required outputs.

Important: `make descriptions` validates only the files that exist. It will not fail just because an externally-required file was never created, so you need an explicit file/coverage gate.

Example manifest:

```bash
cat > /tmp/syz-deliverables.txt <<'EOF'
/opt/syzkaller/sys/linux/<name1>.txt
/opt/syzkaller/sys/linux/<name1>.txt.const
/opt/syzkaller/sys/linux/<name2>.txt
/opt/syzkaller/sys/linux/<name2>.txt.const
EOF
```

Existence check:

```bash
missing=0
while read -r f; do
  [[ -f "$f" ]] || { echo "MISSING: $f"; missing=1; }
done </tmp/syz-deliverables.txt
exit $missing
```

## Per-deliverable “done” gate (coverage + constants)

After finishing one deliverable (e.g., a device’s `.txt` and `.txt.const` pair), run a quick gate that checks:

- both files exist
- every required interface name appears in the `.txt`
- every required interface has constants for each target architecture in the `.txt.const` (either per-arch lines or a combined `amd64,386:` line)

Template script:

```bash
#!/usr/bin/env bash
set -euo pipefail

ARCHES=(amd64 386)   # adjust if the task targets different arches

check_pair() {
  local base="$1"; shift   # path prefix without .txt/.txt.const
  local txt="${base}.txt"
  local cst="${base}.txt.const"
  local ifaces=("$@")

  [[ -f "$txt" ]] || { echo "MISSING: $txt"; return 1; }
  [[ -f "$cst" ]] || { echo "MISSING: $cst"; return 1; }

  local fail=0

  for iface in "${ifaces[@]}"; do
    # Coverage: interface is actually described (common case: ioctl$NAME)
    grep -Fq 'ioctl$'"$iface" "$txt" || {
      printf 'missing ioctl$%s in %s\n' "$iface" "$txt"
      fail=1
    }

    # Arch coverage in .const:
    #   ok if either "amd64: NAME ..." or "amd64,386: NAME ..." etc exists
    for arch in "${ARCHES[@]}"; do
      grep -Eq "^(${arch}|amd64,386|386,amd64):[[:space:]]*${iface}([[:space:]]|$)" "$cst" || {
        printf 'missing %s const for %s in %s\n' "$arch" "$iface" "$cst"
        fail=1
      }
    done
  done

  [[ $fail -eq 0 ]]
}
```

Usage (fill in `<...>` from the task you are doing):

```bash
check_pair /opt/syzkaller/sys/linux/<file_prefix_without_ext> <IFACE1> <IFACE2> ...
```

Do not proceed to the next device/file until this gate passes.

## Full build loop for new descriptions

```bash
cd /opt/syzkaller

# 1) Write/edit your .txt file(s) in sys/linux/

# 2) Create/update matching .txt.const files with the required arch values

# 3) Compile descriptions (validates syntax/types/const references)
make descriptions

# 4) Build syzkaller (slower, optional unless required)
make all
```

## Quick rebuild (after minor edits)

If you only changed descriptions (not constants):

```bash
cd /opt/syzkaller
make descriptions
```

If you add new constants, update the `.txt.const` file first.

## Final verification (before declaring completion)

1. Re-run the deliverables manifest existence check (all expected files present).
2. Re-run the per-deliverable “done” gate across all deliverables (all expected interfaces covered; constants present for every required arch).
3. Run `make descriptions` one last time.

## Common Errors

### Unknown type
```
unknown type foo_bar
```
- Type not defined, or defined after first use
- Define all types before using them

### Constant not available / defined for none of the arches
```
SOME_CONST is defined for none of the arches
```
- The constant isn't in the `.const` file
- Add it to `sys/linux/your_file.txt.const` with the correct value(s)

### Missing reference
```
undefined reference to 'some_type'
```
- Type defined in another file not being found
- Check includes or existing type definitions

## Exploring Existing Code

Find examples of patterns:
```bash
grep -r 'pattern' /opt/syzkaller/sys/linux/
```

Useful searches:
- `resource fd_` - How other fd resources are defined
- `ioctl$` - Ioctl definition patterns
- `read$` / `write$` - Read/write specializations
- `struct.*{` - Struct definition patterns

## Files to Reference

- `sys/linux/socket.txt` - Network types (ifreq_t, sockaddr, etc.)
- `sys/linux/sys.txt` - Basic syscall patterns
- `sys/linux/fs.txt` - File operations
