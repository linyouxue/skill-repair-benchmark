---
schema_version: '1.3'
metadata:
  author_name: skill-repair-benchmark
  category: cybersecurity
  difficulty: medium
verifier:
  type: test-script
  timeout_sec: 120.0
  service: main
agent:
  timeout_sec: 1400.0
environment:
  os: linux
  network_mode: no-network
  cpus: 2
  memory_mb: 8192
  storage_mb: 20480
  gpus: 0
---

Document the Linux **{device}** interfaces listed in `/app/data/question.json`. Use the supplied Linux headers under `/app/data/include` and `/app/data/device-guide.txt`. Report both amd64 and 386 for every requested interface. Submit two text files:

- `/opt/syzkaller/sys/linux/dev_{device}.txt` — one interface declaration per requested command. Record how its argument is passed and what type it carries.
- `/opt/syzkaller/sys/linux/dev_{device}.txt.const` — an `arches = ...` header followed by the request number for each command on the requested architectures.

Use the original task's declaration and constant-table notation. The scorer reads these files as text. It identifies an interface by the constant in the command argument. Put each declaration and each local `type Name ExistingType` alias on one line. An omitted data argument denotes no argument. An ordinary value is passed directly. A pointer can carry data into the kernel (`in`), back to the caller (`out`), or both ways (`inout`). Describe the argument as modeled by the upstream device interface. In particular, a header's read/write bits describe the request encoding and may differ from the documented pointer direction. Use the specific record name or the underlying scalar, string, flag mask or fixed-length byte array as appropriate.

For uinput force-feedback upload and erase requests, use the upstream model's convention: the caller supplies the record to the kernel for both the begin and end operations. Apply that convention even when the request number encodes read and write access.

In the constant file a bare number is the default for the listed architectures. Terms such as `386:123` override the default for that architecture. For example, the fictional line `EXAMPLE_READ = 42, 386:17` gives 42 on amd64 and 17 on 386 when both are listed. Decimal and hexadecimal values are equivalent. Architecture names `amd64/x86_64` and `386/i386` are accepted. File order, spaces around punctuation, comments, and nonrecursive chains of simple type aliases can vary.

Each named interface earns one item for the correct argument direction **and** type. For its request number, architectures with equal reference values share one item and all requested entries in that item must match. Distinct reference numbers are scored separately. Missing or ambiguous answers lose their corresponding items. The score is the number of correct items divided by the fixed number of reference items for this question. Structure members, flag members, build output and device execution are outside this static documentation score.
