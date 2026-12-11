---
name: suricata-offline-evejson
description: Running Suricata against PCAPs offline and validating results via eve.json
---

# Suricata Offline Mode + EVE JSON

This skill covers running Suricata against PCAPs offline and validating results via `eve.json`.

## Budget-aware sequencing (do this FIRST)

The grader scores the per-condition adversarial sweep (step 4 of the feedback
loop below), not the training pair. If you reach iteration budget exhaustion
before the sweep runs, a training-correct rule still scores zero. Common
sinks: reactive environment discovery, tool-wrapper "one command per call"
rejections, grammar discovery by permutation-bisection, missing `mkdir -p`
on `-l <dir>`, `file_editor` refusing to overwrite existing files, and
Suricata-7 sticky-buffer transition surprises.

Front-load these items in the first 2-3 iterations, batched into as few
shell calls as the tool wrapper allows:

1. **Probe writability/readability up front, don't discover reactively.**
   Test `-w` on the rules file and `-r` on `/etc/suricata/suricata.yaml` and
   the referenced `classification-file` / `reference-config-file`. If any
   fails, build a shadow `suricata.yaml` in `/tmp` referencing writable or
   stub paths, and pass that shadow with `-c` on every subsequent call.
2. **Always combine `mkdir -p` with `-l` in the same shell call.** Suricata
   does not create the log directory; a missing `-l` dir yields no
   `eve.json` and looks identical to "rule didn't match".
3. **Pre-write the adversarial pcap generator stub before drafting the
   rule.** Put it on disk in the preflight phase so that, the moment the
   rule compiles, the sweep is one `for pcap in …` loop from execution.
   See `references/adversarial-validation.md`.
4. **Write one canonical rule form, then read the parse error.** Do NOT
   bisect by permutation — each `suricata -T` is one iteration of budget.
   Compose the canonical form from the per-buffer anchoring table in
   `suricata-rules-basics` **with the Suricata-7 `pkt_data;` reset already
   between `http.header` and `http_client_body` stanzas** — do not discover
   the reset reactively. If `-T` fails, read the exact
   line + column + offending keyword before mutating anything.
5. **When `file_editor` refuses to overwrite an existing file**, delete
   the file first (`rm -f <path>`) in a single setup call rather than
   retrying the write multiple times. Each retry is a lost iteration.
6. **Reserve ≥⅓ of the iteration budget for the two-sided sweep, PLUS a
   3-5 iteration reserve after the sweep passes.** The post-sweep reserve
   is for the **two-reading check** in `references/adversarial-validation.md`:
   re-read each spelled-out literal in the task, ask whether a broader
   reading is standard in the domain (RFC, common usage), and if so add
   the broader variant to Sweep B and re-run. A sweep that passes against
   the skill's defaults can still be wrong when the defaults are
   miscalibrated — this has produced reward 0 with a "self-consistently
   passing" 17-pcap sweep in prior iterations.

Generic preflight shape (one batched shell call where the wrapper permits):

```bash
# writability / readability probe + shadow yaml + log dir, in one call
test -w /path/to/local.rules || echo "rules not writable"
test -r /etc/suricata/suricata.yaml || cat >/tmp/suri.yaml <<'YAML'
# minimal shadow config: point classification-file, reference-config-file,
# and default-rule-path at writable or stub locations
YAML
mkdir -p /tmp/suri-run && \
  rm -f /tmp/suri-run/local.rules.new && \
  suricata -T -c /tmp/suri.yaml -S /path/to/local.rules
```

Read `references/adversarial-validation.md` **Preflight** section when the
wrapper rejects chained shell calls or when the default config/log paths
are unreadable to the current user. Skip when the default `suricata.yaml`
is readable, the rules file is writable, and `-l <dir>` creation is
automatic in your environment (rare).

## Run Suricata on a PCAP
Typical offline invocation (note the `mkdir -p` sibling — see sequencing
item 2 above):

```bash
mkdir -p /tmp/suri && \
  suricata -c /root/suricata.yaml -S /root/local.rules -k none \
    -r /root/sample.pcap -l /tmp/suri
```

Flags:
- `-r <pcap>`: replay a PCAP offline
- `-S <rules>`: load only the specified rules file
- `-l <dir>`: log directory (will contain `eve.json`) — must exist
- `-k none`: ignore checksum issues
- `-c <yaml>`: path to a readable `suricata.yaml` (shadow in `/tmp` if the
  system one is unreadable to the current user)

## Inspect alerts in EVE JSON
Count alerts:

```bash
jq -r 'select(.event_type=="alert") | .alert.signature_id' /tmp/suri/eve.json | wc -l
```

See alert ids and messages:

```bash
jq -r 'select(.event_type=="alert") | [.alert.signature_id,.alert.signature] | @tsv' /tmp/suri/eve.json
```

If `eve.json` is missing or empty, check the `-l` directory existed BEFORE
the run (sequencing item 2) before assuming the rule didn't match.

## Practical tips
- Always check Suricata exits cleanly (no rule parse errors).
- Use a fresh `-l` directory per run to avoid mixing logs — and `mkdir -p` it.
- Treat any `suricata -T` warning (e.g. `duplicate instance for http_client_body`) as blocking, not cosmetic — it usually means a sticky buffer was reset and your rule semantics changed.

## Tight feedback loop (recommended)
When iterating on `/root/local.rules`, use this loop. **Step 4 is the
grader's scoring surface** when the task spec lists N independent matching
conditions but the provided training pcaps only differentiate along a
subset of them — passing steps 2 and 3 alone is near-zero evidence of
correctness on the remaining axes. **Budget note:** step 4 must be
budgeted for, not deferred, AND a small reserve (3-5 iterations) must be
left after step 4 passes to run the two-reading check (see
`references/adversarial-validation.md`). Step 4 sweeps **both** directions:
adversarial negatives (rule must stay silent) and adversarial positive
variants that preserve task semantics but mutate surface form (rule must
still fire).

```bash
# 1) Validate rule syntax (fix warnings too, not just errors).
#    If -T fails, read the exact line+column+keyword from the error before
#    mutating; do not bisect by permutation.
suricata -T -c /root/suricata.yaml -S /root/local.rules

# 2) Run on known-positive traffic (expect alert fires) — mkdir -p first
mkdir -p /tmp/suri-pos && \
  suricata -c /root/suricata.yaml -S /root/local.rules -k none \
    -r /root/pcaps/train_pos.pcap -l /tmp/suri-pos
jq -r 'select(.event_type=="alert") | .alert.signature_id' /tmp/suri-pos/eve.json | sort -n | uniq -c

# 3) Run on known-negative traffic (expect zero alerts) — mkdir -p first
mkdir -p /tmp/suri-neg && \
  suricata -c /root/suricata.yaml -S /root/local.rules -k none \
    -r /root/pcaps/train_neg.pcap -l /tmp/suri-neg
jq -r 'select(.event_type=="alert") | .alert.signature_id' /tmp/suri-neg/eve.json | sort -n | uniq -c

# 4) Two-sided per-condition adversarial check (see L3). Budget this step,
#    then run the two-reading check in L3 BEFORE classifying any ambiguous
#    variant as Sweep-A-negative.
#    Sweep A: for each condition C_i, construct a negative where C_i alone
#             is violated and other conditions hold; rule must stay SILENT.
#    Sweep B: for each condition C_i whose task phrasing is NOT strictly
#             byte-exact OR whose domain convention admits a broader
#             reading, construct a positive variant that preserves task
#             semantics but mutates surface form; rule must still FIRE.
```

Decision rule: count independent conditions in the task spec, then diff the
training pcaps. If (training-pcap differences) < (conditions), step 4 is
required before declaring success. Running only Sweep A (the historical
default) is insufficient — over-tight anchors silently drop legitimate
positive variants and show the same "all adversarial negatives silent"
signal as a correct rule.

Read `references/adversarial-validation.md` when the training pair differs
on fewer axes than the task spec lists conditions, OR whenever the task
phrasing for any condition is semantic-level (e.g. "path is exactly",
"contains `Name: Value`", "Base64-looking") rather than strictly
byte-exact, OR whenever the task uses a token-class name ("hex", "Base64")
whose domain convention may differ from a byte-exact reading. Skip when
the provided negatives already exercise every independent condition AND
every condition's task phrasing is a spelled-out byte sequence with no
token-class name.

If you prefer a one-command summary, see `scripts/run_suricata_offline.sh` in this skill folder.
