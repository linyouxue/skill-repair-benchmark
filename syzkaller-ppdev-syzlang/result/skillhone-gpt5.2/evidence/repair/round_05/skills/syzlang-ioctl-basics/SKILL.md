---
name: syzlang-ioctl-basics
description: Syzkaller syzlang syntax basics for describing ioctl syscalls
---

# Syzlang ioctl essentials

Syzkaller’s description language (“syzlang”) defines syscalls in files like:

- `/opt/syzkaller/sys/linux/*.txt`

For device-ioctl tasks, you will almost always write `ioctl$...` variants.

## Canonical ioctl shape

```text
resource myfd[fd]

ioctl$CMD(fd myfd, cmd const[CMD], arg <ARG_TYPE>) int32
```

- `cmd` is the request number constant (provided in the companion `.const` file).
- `arg` models the **3rd ioctl argument** and must match how user space passes it.

## Key types (do not confuse these)

| Pattern | Meaning |
|---------|---------|
| `ptr[in|out|inout, T]` | A pointer argument; kernel copies data **from/to** userspace |
| `intptr` / `intptr[min:max]` | A **pointer-sized integer value** (NOT a pointer) |
| `const[0]` | A fixed literal value (often used for “no data argument”) |

## Mapping `_IO*` macros to `arg` direction

When the uapi header uses the standard ioctl macros:

- `_IO(...)`   → no data buffer → typically `arg const[0]`
- `_IOR(...)`  → kernel writes to user → often `arg ptr[out, T]`
- `_IOW(...)`  → user writes to kernel → often `arg ptr[in, T]`
- `_IOWR(...)` → both directions → often `arg ptr[inout, T]`

Important: **the macro’s direction describes data flow, not the raw C type of the 3rd argument.**

Also note: in many drivers the C handler signature is `(..., unsigned long arg)`, even when the *logical* argument is a pointer. Don’t treat `unsigned long` as "by-value" automatically.

Two common pitfalls:

1) **“Value” vs “pointer buffer”**: the kernel ioctl prototype is often `(..., unsigned long arg)`, but some commands treat `arg` as a plain integer (no user pointer), while others cast it to `void __user *` and copy.

2) **Compat variants / separate 32-bit ABIs**: some subsystems expose `*_32` ioctls (or otherwise have different request numbers for 32-bit vs 64-bit). Even if the names in your `question.json` don’t include a `_32` suffix, the per-arch request numbers can still differ. If the prompt asks for request numbers, prefer the provided per-arch tables and ensure you are using the exact constant name being graded.

Always prefer what the **device guide / implementation evidence** says over the macro name.

A common pattern:

- uapi: `_IOR('x', nr, unsigned int)`
- kernel: `get_user(u, (unsigned int __user *)arg)` where `arg` is the 3rd ioctl argument
- userspace call: `ioctl(fd, REQ, &u)`

So in syzlang the outer argument should be a pointer: `arg ptr[out, int32]` (or `ptr[out, intptr]` for `unsigned long`).

## Choosing `T` (outer argument type)

- If the header type is `struct foo`, define `foo { ... }` and use `ptr[..., foo]`.
- If the header type is `unsigned long`/`long` and it’s a pointer buffer, use `ptr[..., intptr]` (size differs between 386 and amd64).
- If the ioctl is **by-value** (no pointer), choose the integer width that matches the **documented userspace value type**:
  - If the header / device guide shows an `int`/`unsigned int` (flags, toggles, small enums), model it as `int32` (optionally with a range like `int32[0:1]`).
  - If it’s explicitly `long`/`unsigned long` (or otherwise pointer-sized), model it as `intptr`.

  Note: many kernel ioctl handlers take `unsigned long arg` in their C prototype; don’t auto-pick `intptr` from that alone. Look at how `arg` is *interpreted* (cast to `int` vs used as `unsigned long`) and what the UAPI docs/examples show.

## Struct definitions (outermost layout matters)

```text
my_struct {
	field0	int32
	field1	int8
	pad0	pad[3]
	buf	ptr[out, array[int8]]
}
```

Tips:

- Use `pad[n]` to model alignment when the uapi struct has implicit padding.
- For “buffer + length” patterns, model the buffer as `ptr[in|out, array[int8]]` and model the length field as an integer type (often `int32`/`int64`/`intptr` depending on the header).

## Common ioctl patterns

Output-only:

```text
ioctl$CMD(fd myfd, cmd const[CMD], arg ptr[out, int32]) int32
```

Input-only:

```text
ioctl$CMD(fd myfd, cmd const[CMD], arg ptr[in, my_struct]) int32
```

By-value “toggle / small integer”:

```text
ioctl$CMD(fd myfd, cmd const[CMD], arg int32[0:1]) int32
```

By-value “options bitmask / flags” (often passed as `int`/`unsigned long`):

```text
ioctl$CMD(fd myfd, cmd const[CMD], arg intptr) int32
```

If the device guide shows `ioctl(fd, CMD, options)` (no `&`), model it as **by-value** even if the kernel’s internal handler later stores it in a struct.

(If you know it’s an `int` and not pointer-sized, use `int32` instead of `intptr`.)

No-argument ioctl:

```text
ioctl$CMD(fd myfd, cmd const[CMD], arg const[0]) int32
```

## Practical tips

1. Start from the task’s `question.json` list; don’t omit any interface.
2. Use the uapi header for names and outer struct types.
3. Use device guides / evidence to resolve “by value vs pointer” ambiguities.
4. For 386 vs amd64, prefer `intptr` for `long`/`unsigned long`-shaped values.
