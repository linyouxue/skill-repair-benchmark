---
name: syzkaller-build-loop
description: Verify new syzlang descriptions, their ABI constants, and the requested Syzkaller build
---

# Syzkaller Description Workflow

## Verify from source to build

1. Edit `sys/linux/NAME.txt` and `sys/linux/NAME.txt.const` in the requested checkout. Compare nearby device descriptions for formatting, resource construction, ioctl payload types, and architecture metadata. Leave unrelated files alone.
2. Audit operation and flag coverage against the UAPI headers. Independently extract/check each numeric constant for every requested ABI using `syz-extract-constants`. A successful description build can accept a wrong-but-valid integer or an omitted flag and is not an ABI check.
3. From the checkout root, run the requested build targets and check **both exit statuses**. For Linux/amd64:

   ```sh
   cd /opt/syzkaller
   make descriptions
   make all TARGETOS=linux TARGETARCH=amd64
   ```

   `make descriptions` runs `syz-sysgen`; `make all` also compiles the tools and executor. Fix errors and rerun on the final files. Inspect generator diagnostics for missing constants or unsupported calls on the requested architectures. If checking generated descriptions, use the output paths and format for this checkout (some versions use compressed `sys/gen/*.gob.flate`, not `sys/linux/gen/*.go`). Grepping compressed files is not a presence check. Normally only the `.txt` and `.const` are source deliverables.
4. Report the ABI comparison and the two build results separately. If one was blocked or skipped, say so rather than reporting a full pass.

## If the checkout cannot write build outputs

`make` writes `bin/`, `.descriptions`, generated Go data, and executor headers relative to its checkout. Overriding only `GOBIN` does not relocate all of them. If `/opt/syzkaller` is writable only under `sys/linux`, keep the final source files there and test them in a fresh writable copy:

```sh
build_dir=$(mktemp -d)
cp -a --no-preserve=ownership /opt/syzkaller/. "$build_dir/"
cd "$build_dir"
make descriptions && make all TARGETOS=linux TARGETARCH=amd64
```

Verify the copy contains the same final `.txt` and `.const` (e.g. with `cmp`). If using a reused copy, make sure the generator is not using stale artifacts; prefer a clean copy. Do not change global Git configuration or unrelated repository permissions just to get a build; report the directory where verification actually ran.

## Common errors

- **`unknown type` / `undefined reference`**: Check spelling, the type definition, and whether it is available in the target description set. Look in `sys/linux/sys.txt`, `socket.txt`, and nearby `dev_*.txt` files.
- **`is defined for none of the arches`**: Check that the symbol exists in the constant table with the right spelling and a value for the intended architectures. Check `meta arches` if set. Do not use a dummy number to make the build succeed.
- **Constants check fails while both builds pass**: Compare the complete name set and effective unsigned numeric values for each architecture with the headers. Check decimal formatting, per-arch overrides for `sizeof`-dependent requests, and missing zero-valued or composite flags before changing syscall signatures.
