---
name: syzlang-ioctl-basics
description: Describe ioctl-based device interfaces in syzlang with correct outer
  argument type and passing mode.
---

## Steps
1. For each ioctl (using the exact names from the device’s `question.json` list), locate its UAPI definition under `/app/data/include/` (e.g., `grep -R -n "NAME" /app/data/include`) and identify:
   - Whether it is defined via `_IO/_IOR/_IOW/_IOWR` (and the C type parameter inside the macro), or
   - Whether it is a raw numeric ioctl (no encoded data type/size), in which case you must infer the intended arg type from docs/evidence.
2. Confirm the *actual* passing mode using implementation evidence in `/app/data/<device>/evidence/` by jumping to the ioctl’s handler/case and checking how `arg` is used:
   - If the kernel reads the user object at `arg` (`copy_from_user`, `get_user`, deref of `__user *argp`), model the third argument as `ptr[in, TYPE]`.
   - If the kernel writes the user object at `arg` (`copy_to_user`, `put_user`), use `ptr[out, TYPE]` (choose `TYPE` from what is written, e.g., `int32` vs `intptr` for `unsigned long`).
   - If it does both on the same user object at `arg`, use `ptr[inout, TYPE]`.
   - If the kernel only copies the outer struct from user but then uses *embedded* user pointers inside that struct for data transfer, keep the outer arg as `ptr[in, STRUCT]` and model the embedded pointer fields with the correct `ptr[in/out/inout, ...]` direction based on how those buffers are accessed.
   - If the kernel treats `arg` as a by-value scalar (casts/comparisons/bit-ops on `arg` rather than dereferencing it), match the *UAPI/evidence* width:
     - `int`/`u32`/`__s32`/`__u32` → `int32`
     - `long`/`unsigned long`/`size_t` → `intptr`
     - `__s64`/`__u64` → `int64`
   - If the ioctl ignores `arg`, use `arg const[0]`.
3. Write a specialized declaration using syzkaller’s `$` variant form:
   - `ioctl$NAME(fd <fd_resource>, cmd const[NAME], arg <arg_type>) int32`
   with `<arg_type>` chosen from step 2.
4. Define any needed structs/unions before first use; mirror field widths from headers, and represent C pointers as `ptr[...]`/`intptr` so struct sizes naturally differ on amd64 vs 386.
5. Cross-check patterns by grepping only within the relevant trees (e.g., `grep -R -n "ioctl\\$NAME" /opt/syzkaller/sys/linux`) and run `cd /opt/syzkaller && make descriptions` to ensure the file compiles.

## Expected Result
`dev_<device>.txt` compiles and each ioctl correctly encodes whether the third argument is passed by value, via input/output/inout pointer, or omitted.
