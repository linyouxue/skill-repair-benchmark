---
name: syzlang-ioctl-basics
description: Describe ioctl-based device interfaces in syzlang with correct outer
  argument type and passing mode.
---

## Steps
1. For each ioctl (using the exact names from the device’s `question.json` list), locate its UAPI definition under `/app/data/include/` (e.g., `grep -R -n "NAME" /app/data/include`) and identify whether it is:
   - `_IO(type, nr)` / `_IOR(type, nr, C_type)` / `_IOW(type, nr, C_type)` / `_IOWR(type, nr, C_type)` (record both the macro kind and the `C_type`), or
   - a raw numeric ioctl (no encoded data type/size), in which case you must infer the intended arg type from docs/evidence.
2. Decide the *actual* passing mode and outer arg type using the macro form as a baseline and `/app/data/<device>/evidence/` as confirmation:
   - For `_IOR/_IOW/_IOWR`, model the third argument as a user pointer to the macro `C_type` with direction `out/in/inout` respectively, unless the handler evidence clearly shows a different outer object is used.
   - For `_IO`, default to `arg const[0]` (no data) unless evidence shows the kernel consumes a scalar value in `arg`.
   - In the handler evidence, determine direction by how the kernel accesses the user object: `copy_from_user`/`get_user`/deref of `__user *` → `ptr[in, TYPE]`; `copy_to_user`/`put_user` → `ptr[out, TYPE]`; both on the same object → `ptr[inout, TYPE]` (don’t use `inout` unless you actually see both).
   - If the kernel only copies the outer struct from user but then uses embedded user pointers inside that struct for data transfer, keep the outer arg as `ptr[in, STRUCT]` and model the embedded pointer fields with the correct `ptr[in/out/inout, ...]` direction based on how those buffers are accessed.
   - If the kernel treats `arg` as a by-value scalar (casts/comparisons/bit-ops on `arg`, no deref), infer the width from the cast/variable type used inside the handler (the ioctl prototype’s `unsigned long arg` is not informative):
     - `int`/`unsigned int`/`u32`/`__u32` → `int32`
     - `__s64`/`__u64` → `int64`
     - `long`/`unsigned long`/`size_t` → `intptr`
   - If the ioctl ignores `arg`, use `arg const[0]`.
3. Write a specialized declaration using syzkaller’s `$` variant form:
   - `ioctl$NAME(fd <fd_resource>, cmd const[NAME], arg <arg_type>) int32`
   with `<arg_type>` chosen from step 2.
4. Define any needed structs/unions before first use; mirror field widths from headers, and represent C pointers as `ptr[...]`/`intptr` so struct sizes naturally differ on amd64 vs 386.
5. Cross-check locally (no network): grep existing syzkaller linux descriptions for similar ioctls/patterns (e.g., `grep -R -n "ioctl\\$NAME" /opt/syzkaller/sys/linux`), then run an available local parser/formatter (`/opt/syzkaller/bin/syz-fmt` on the modified `.txt`; optionally `make descriptions` if present) to confirm the file parses and referenced types/consts resolve.

## Expected Result
`dev_<device>.txt` parses and each ioctl correctly encodes whether the third argument is passed by value, via input/output/inout pointer, or omitted.
