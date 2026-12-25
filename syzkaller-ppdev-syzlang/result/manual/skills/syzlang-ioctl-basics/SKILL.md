---
name: syzlang-ioctl-basics
description: Syzkaller syzlang syntax basics for describing ioctl syscalls
---

# Syzlang Ioctl Basics

Syzkaller's description language (syzlang) describes syscalls for fuzzing.
Description files are located at `/opt/syzkaller/sys/linux/*.txt`.

## Syscall Syntax

Basic form:
```
syscall_name(arg1 type1, arg2 type2, ...) return_type
```

Specialized syscalls use `$` suffix:
```
syscall$VARIANT(args...) return_type
```

## Common Type Patterns

| Pattern | Meaning |
|---------|---------|
| `const[VALUE]` | Fixed constant value |
| `flags[flag_set]` | Independently selectable options passed by value |
| `flags[flag_set, type]` | Flag field with explicit storage type |
| `ptr[direction, type]` | Pointer (in, out, inout) |
| `intptr[min:max]` | Word-sized integer constrained to a range |
| `int8`, `int16`, `int32` | Fixed-size integers |
| `int16be`, `int32be` | Big-endian integers |
| `array[type]` | Variable-length array |
| `array[type, count]` | Fixed-length array |

## Ioctl Patterns

For a static inventory, determine how the caller passes the outer argument from the supplied guide and implementation. Follow the handler to the actual reads and writes. A nested buffer or a return value does not determine the outer pointer direction.

### Write the caller's choice into the argument field

For each by-value input, read the guide for the values the caller may choose. Follow references to a companion operation even when only one operation is requested. Write the corresponding field immediately. The dispatcher's integer parameter gives the calling convention.

In this fictional panel guide, HIDE removes any combination of overlays listed under SHOW. LIGHT turns one lamp off or on. WAIT takes a count of ticks. All three inputs travel in the same kind of machine word.

```
overlays = GRID, LABELS
ioctl$HIDE(fd fd_panel, cmd const[HIDE], arg flags[overlays])
ioctl$LIGHT(fd fd_panel, cmd const[LIGHT], arg intptr[0:1])
ioctl$WAIT(fd fd_panel, cmd const[WAIT], arg intptr)
```

Read those lines back. HIDE can select GRID and LABELS together, so it names their set even though it removes bits. LIGHT has two states, so its range appears in the field. Only WAIT measures a quantity. Apply this check to each saved by-value field. Keep a bare `intptr` only when you can identify the unrestricted numeric value in the source. For a command without caller data, omit the argument or use a fixed zero.

For ioctls with output:
```
ioctl$CMD(fd fd_type, cmd const[CMD], arg ptr[out, int32])
```

For ioctls with input:
```
ioctl$CMD(fd fd_type, cmd const[CMD], arg ptr[in, struct_type])
```

For a two-state switch:
```
ioctl$CMD(fd fd_type, cmd const[CMD], arg intptr[0:1])
```

For ioctls using ifreq structure (from socket.txt):
```
ioctl$CMD(fd fd_type, cmd const[CMD], arg ptr[in, ifreq_t[flags[flag_set, int16]]])
```

## Struct Definitions

Structs must have typed fields:
```
struct_name {
    field1    type1
    field2    type2
}
```

## Flag Sets

Define reusable flag sets:
```
flag_set_name = FLAG1, FLAG2, FLAG3
```

Use `flags[flag_set_name]` for a by-value mask. Specify a width such as `flags[flag_set_name, int16]` only for a documented 16-bit field.

## Resources

File descriptor resources:
```
resource resource_name[fd]
```

## Read/Write Syscalls

For specialized read/write:
```
read$suffix(fd fd_type, buf ptr[out, buffer_type], count len[buf])
write$suffix(fd fd_type, buf ptr[in, buffer_type], count len[buf])
```

## Tips

1. Check existing files for patterns (e.g., `sys/linux/socket.txt`)
2. For build tasks, run `make descriptions` after edits to validate syntax
3. Some constants only exist on certain architectures
4. Use `ptr[in, ...]` for input, `ptr[out, ...]` for output
