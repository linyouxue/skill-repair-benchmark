---
name: syzlang-ioctl-basics
description: Modeling ioctl syscall variants, resources, argument direction, and UAPI types in syzlang
---

# Syzlang Ioctl Basics

Use Linux UAPI headers and nearby `sys/linux/dev_*.txt` files. A syscall variant uses the form `syscall_name$VARIANT(args...) return_type`; omit the return type for ordinary status returns.

## Resources and numbered devices

```text
resource fd_example[fd]

syz_open_dev$example(dev ptr[in, string["/dev/example#"]], id intptr, flags flags[open_flags]) fd_example
```

Pass the same specialized fd type to its ioctl variants. `#` is the numbered-device placeholder for `syz_open_dev`. Look at `dev_hidraw.txt` or `dev_i2c.txt` for patterns.

## Match the kernel ABI

Read the ioctl macro and its payload declaration, then confirm actual argument handling in the driver if it differs from the encoded direction. `_IOW` normally means userspace **writes to** the kernel (`ptr[in, ...]`); `_IOR` means userspace **reads from** the kernel (`ptr[out, ...]`); `_IOWR` usually uses `ptr[inout, ...]`. For `_IO` with no third argument omit it, following surrounding descriptions; some legacy `_IO` commands instead consume a scalar or pointer, so check semantics rather than relying on the mnemonic alone.

```text
ioctl$CMD_NOP(fd fd_example, cmd const[CMD_NOP])
ioctl$CMD_GET(fd fd_example, cmd const[CMD_GET], arg ptr[out, int32])
ioctl$CMD_SET(fd fd_example, cmd const[CMD_SET], arg ptr[in, flags[example_flags, int32]])
ioctl$CMD_XCHG(fd fd_example, cmd const[CMD_XCHG], arg ptr[inout, example_struct])

example_struct {
	mask	int8
	val	int8
}

example_flags = EXAMPLE_F1, EXAMPLE_F2
```

`const[VALUE]` selects a fixed command; `flags[set, int32]` models a 32-bit flag value; `int32[0:1]` constrains an integer; and `intptr` is a pointer-*sized integer*, not a pointer to another argument. Use `ptr[...]` to model indirection. Other useful types include `int16be`/`int32be` for big-endian fields and `array[type, count]` for fixed-size arrays. Preserve field order, widths, alignment, and padding. Use fixed widths for C `unsigned char` (`int8`) and `int` (`int32` on Linux x86); reuse a matching architecture-sized layout for structures containing C `long` where appropriate. For example, the shared `timeval` in `sys/linux/sys.txt` has ABI-sized fields. `ppdev_frob_struct` is two bytes in `{ mask, val }` order.

For ppdev, include the two requested headers, use `fd_ppdev` and `/dev/parport#`, and cross-check the ioctl names and count against the 23 live macros rather than the obsolete placeholders. Model the IEEE1284 mode and modifiers used by the mode operations separately from ppdev flags and from the hardware capability mask. Check the complete set of names, including documented zero-valued selectors and aggregate masks if they are part of the requested flag definitions. See `syz-extract-constants` to verify the actual values and obtain both timeout ioctl encodings.

For specialized `read`/`write` calls, use `buf ptr[out, buffer_type]` for a read or `buf ptr[in, buffer_type]` for a write, and `count len[buf]`. Add them only if needed for the task.

Run `make descriptions` (see `syzkaller-build-loop`) after editing. This checks the description, not whether Linux agrees with your constant numbers.
