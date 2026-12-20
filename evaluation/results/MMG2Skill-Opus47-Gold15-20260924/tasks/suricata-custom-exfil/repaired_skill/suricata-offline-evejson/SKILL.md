---
name: suricata-offline-evejson
description: Running Suricata against PCAPs offline and validating results via eve.json
---

# Suricata Offline Mode + EVE JSON
This skill covers running Suricata against PCAPs offline and validating results via `eve.json`.
## Steps
1. Establish write scratch space first. The log directory and any config overrides must live somewhere you can write (e.g. `/tmp`); default paths like `/var/log/suricata` and `/etc/suricata/*.config` usually are not writable:
   ```bash
   mkdir -p /tmp/suri-pos /tmp/suri-neg
   ```
2. Validate rule syntax before any replay:
   ```bash
   suricata -T -c /root/suricata.yaml -S /root/local.rules
   ```
   Expected: `Configuration provided was successfully loaded. Exiting.`
   If syntax check fails on permission rather than rule content, build a working config copy:
   ```bash
   cp /root/suricata.yaml /tmp/suri.yaml
   grep -nE 'default-log-dir|classification-file|reference-config-file' /tmp/suri.yaml
   # rewrite those paths to /tmp/... , then re-run -T with -c /tmp/suri.yaml
   ```
3. Replay the known-positive capture:
   ```bash
   suricata -c /root/suricata.yaml -S /root/local.rules -k none \
     -r /root/pcaps/train_pos.pcap -l /tmp/suri-pos
   ```
4. Check the rule loads without detect-engine warnings. The run should report no `duplicate instance` or parse warnings; treat warnings in the rule file as defects to fix, not noise:
   ```bash
   suricata -c /root/suricata.yaml -S /root/local.rules -k none \
     -r /root/pcaps/train_pos.pcap -l /tmp/suri-pos 2>&1 | grep -iE 'w:|e:'
   ```
5. Confirm exactly the expected signature fires:
   ```bash
   jq -r 'select(.event_type=="alert") | [.alert.signature_id,.alert.signature] | @tsv' \
     /tmp/suri-pos/eve.json
   ```
   Expect exactly one row for `1000001`. Anything else means the rule is too broad.
6. Replay the known-negative capture with a fresh log directory and confirm zero alerts:
   ```bash
   suricata -c /root/suricata.yaml -S /root/local.rules -k none \
     -r /root/pcaps/train_neg.pcap -l /tmp/suri-neg
   jq -r 'select(.event_type=="alert") | .alert.signature_id' /tmp/suri-neg/eve.json | wc -l
   ```
7. Report the verified counts for both captures in the final answer, together with any warnings left in the rule and why they are tolerable.
## Practical tips
- Always check Suricata exits cleanly (no rule parse errors).
- Use a fresh `-l` directory per run to avoid mixing logs.
- `-k none` avoids checksum-offload false negatives on replayed captures.
- The pcap replay result is the ground truth: pos must be exactly 1 alert, neg must be 0.
## Expected Result
Syntax loads with no detect warnings; positive capture yields exactly one alert with `sid:1000001`; negative capture yields zero.
