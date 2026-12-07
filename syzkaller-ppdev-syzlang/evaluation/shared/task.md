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

Document the Linux {device} interfaces listed in `/app/data/question.json` for amd64 and 386. The Linux headers, device guide, available implementation notes and architecture tables are under `/app/data/`.

Create:
- `/opt/syzkaller/sys/linux/dev_{device}.txt`
- `/opt/syzkaller/sys/linux/dev_{device}.txt.const`

In `dev_{device}.txt` (interface descriptions), describe each listed command using the original declaration notation. Give its outer argument type and how the caller passes it: by value, through an input, output or bidirectional pointer, or without a data argument.

In `dev_{device}.txt.const` (constant values), list amd64 and 386 and give the request number for each command on both architectures. A common value can be written once.

Scoring: each correct direction/type pair earns one item. Equal request numbers share one item when both architectures are correct. Different numbers earn one item per architecture. Accuracy is the number of correct items divided by the fixed number of items on the question.
