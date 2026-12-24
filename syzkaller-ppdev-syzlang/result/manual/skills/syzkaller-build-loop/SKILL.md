---
name: syzkaller-build-loop
description: Full build workflow for adding new syscall descriptions to syzkaller
---

# Syzkaller Description Workflow

## Static documentation tasks

For document-only work, use the supplied files and stop after the checks below. **Start by reading the question lists with a tool.** While work remains, pair any progress note with the action it describes in the same turn. For example, if you say you are saving a file, call the writer in that response. A note on its own can end the session.

1. Use the lists as your inventory. Check the output directory, read the architecture tables once and start with the first device.
2. **Save this device's description and constants before researching the next device.** Look up its commands together. For each by-value input, choose the final argument spelling from the example in `syzlang-ioctl-basics` as you read the guide. If a detail needs more research, save the supported entries now and come back to that detail after the other devices have files.
3. Use a file-writing tool for each pair and confirm the files exist. If a write failed, fix it immediately.
4. Read back the saved lines alongside each question list. Check every requested name once per file, both architecture values, and the actual argument field for each switch, option set and quantity. Fill gaps, verify corrections, then finish. Skip installation, builds and unrelated examples.

## Full Build Loop for New Descriptions

When adding new syscall descriptions, follow this workflow:

```bash
cd /opt/syzkaller

# 1. Write/edit your .txt file in sys/linux/

# 2. Create a .const file with constant values (see syz-extract-constants skill)
#    The .const file should be named: sys/linux/your_file.txt.const

# 3. Compile descriptions
make descriptions

# 4. Build syzkaller
make all
```

## Quick Rebuild (After Minor Edits)

If you only changed descriptions (not constants):

```bash
cd /opt/syzkaller
make descriptions   # Runs syz-sysgen to compile descriptions
```

If you add new constants, update the `.const` file first.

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
- Add it to `sys/linux/your_file.txt.const` with the correct value

### Missing reference
```
undefined reference to 'some_type'
```
- Type defined in another file not being found
- Check includes or existing type definitions

## Exploring Existing Code

Find examples of patterns:
```bash
grep -r "pattern" /opt/syzkaller/sys/linux/
```

Useful searches:
- `resource fd_` - How other fd resources are defined
- `ioctl\$` - Ioctl definition patterns
- `read\$` / `write\$` - Read/write specializations
- `struct.*{` - Struct definition patterns

## Files to Reference

- `sys/linux/socket.txt` - Network types (ifreq_t, sockaddr, etc.)
- `sys/linux/sys.txt` - Basic syscall patterns
- `sys/linux/fs.txt` - File operations
