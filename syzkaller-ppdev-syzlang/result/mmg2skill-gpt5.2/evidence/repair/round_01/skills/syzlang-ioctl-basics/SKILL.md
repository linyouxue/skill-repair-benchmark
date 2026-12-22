---
name: syzlang-ioctl-basics
description: Describe ioctl-based device interfaces in syzlang with correct outer
  argument type and passing mode.
---

## Steps
1. For each ioctl, start from its UAPI header definition (under `/app/data/include/`) to identify the nominal “argument type” and whether the ioctl is declared as none/read/write/readwrite (`_IO`, `_IOR`, `_IOW`, `_IOWR`).
2. Confirm the *actual* passing mode using implementation evidence (case handlers in `evidence/`):
   - If the kernel reads user memory (`copy_from_user`, `get_user`, deref of `__user *`), model the third argument as `ptr[in, TYPE]`.
   - If the kernel writes to user memory (`copy_to_user`, `put_user`), use `ptr[out, TYPE]`.
   - If it does both, use `ptr[inout, TYPE]`.
   - If the kernel treats `arg` as a plain integer (no user-pointer dereference), model it as a by-value scalar (`int32`, `int64`, or `intptr[...]`).
   - If the ioctl ignores `arg`, use `arg const[0]`.
3. Write a specialized declaration using syzkaller’s `$` variant form:
   - `ioctl$NAME(fd <fd_resource>, cmd const[NAME], arg <arg_type>) int32`
   with `<arg_type>` chosen from step 2.
4. Define any needed structs/unions before first use; mirror field widths from headers, and represent C pointers as `ptr[...]`/`intptr` so struct sizes naturally differ on amd64 vs 386.
5. Cross-check patterns by grepping existing syzkaller descriptions in `/opt/syzkaller/sys/linux/` (e.g., `grep -R "ioctl\\$NAME" -n /opt/syzkaller/sys/linux`) and run `make descriptions` to ensure the file compiles.

## Expected Result
`dev_<device>.txt` compiles and each ioctl correctly encodes whether the third argument is passed by value, via input/output/inout pointer, or omitted.
