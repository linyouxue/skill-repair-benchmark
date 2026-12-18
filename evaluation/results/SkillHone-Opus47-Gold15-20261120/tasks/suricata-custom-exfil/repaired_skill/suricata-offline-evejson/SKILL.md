---
name: suricata-offline-evejson
description: Running Suricata against PCAPs offline and validating rules via eve.json, including unwritable-config workarounds
---

# Suricata Offline Mode + EVE JSON

This skill covers running Suricata against PCAPs offline and validating results via `eve.json`.

## Run Suricata on a PCAP
Typical offline invocation:

```bash
mkdir -p /tmp/suri
suricata -c /root/suricata.yaml -S /root/local.rules -k none -r /root/sample.pcap -l /tmp/suri
```

Flags:
- `-r <pcap>`: replay a PCAP offline
- `-S <rules>`: load only the specified rules file
- `-l <dir>`: log directory — **always pass an existing, writable directory** (see below)
- `-k none`: ignore checksum issues (captures made with offloading often have bad checksums)
- `-T`: configuration/rule test mode, exits without processing packets
- `-v`: more verbose console output; `--runmode single` (or `-vvv`) is handy when you want
  readable single-threaded engine output while debugging a rule

## Two failures that block an unprivileged run
On a stock install the bundled `suricata.yaml` points at paths the task user cannot read/write, and
Suricata **aborts** before touching your rule. Both look like "my rule is broken" but are not:

1. `default-log-dir: /var/log/suricata/`
   ```
   E: suricata: The logging directory "/var/log/suricata/" supplied by ... (default-log-dir) is not writable. Shutting down the engine
   ```
   → always add `-l /tmp/suri` (any writable dir). `-l` overrides `default-log-dir`.

2. `classification-file` / `reference-config-file` under `/etc/suricata/` (often mode 600, owned by
   `suricata`) and `/etc/suricata/threshold.config`:
   ```
   W: classification-config: could not open: "/etc/suricata/classification.config": Permission denied
   E: classification-config: please check the "classification-file" option in your suricata.yaml file
   E: suricata: initializing detection engine failed.
   ```
   → work on a copy of the config with those paths redirected to readable files:

   ```bash
   mkdir -p /tmp/suri-cfg
   cp /root/suricata.yaml /tmp/suri-cfg/suricata.yaml
   sed -i -e 's|^default-log-dir:.*|default-log-dir: /tmp/suri|' \
          -e 's|^\(\s*\)classification-file:.*|\1classification-file: /tmp/suri-cfg/classification.config|' \
          -e 's|^\(\s*\)reference-config-file:.*|\1reference-config-file: /tmp/suri-cfg/reference.config|' \
          -e 's|^\(\s*\)threshold-file:.*|\1threshold-file: /tmp/suri-cfg/threshold.config|' \
          /tmp/suri-cfg/suricata.yaml
   touch /tmp/suri-cfg/classification.config /tmp/suri-cfg/reference.config /tmp/suri-cfg/threshold.config
   ```

   The `threshold.config` warning (`Error opening file: "/etc/suricata//threshold.config": Permission
   denied`) is harmless — leave it or point it at the empty file above.

Also: do not rely on `sudo` — it is frequently absent in the container (`bash: sudo: command not
found`). Never edit the supplied `/root/suricata.yaml` itself; keep the workaround copy in `/tmp`.

## Always read the exit code and grep for errors
Piping through `tail` hides success/failure and strips the exit status (`... | tail -20` reports
`tail`'s status, not Suricata's). Prefer:

```bash
suricata -T -c /tmp/suri-cfg/suricata.yaml -S /root/local.rules -l /tmp/suri 2>&1 | grep -E '^(E|W):' ; echo "rc=${PIPESTATUS[0]}"
```

Notes on what you see:
- `i: suricata: Configuration provided was successfully loaded. Exiting.` = rule file parsed.
- `W: detect: duplicate instance for http_client_body ...` = legacy buffer name; usually harmless, but
  see `suricata-rules-basics` for the current spelling.
- `E:` = real problem; fix before running pcaps.

## Inspect alerts in EVE JSON
Count alerts:

```bash
jq -r 'select(.event_type=="alert") | .alert.signature_id' /tmp/suri/eve.json | wc -l
```

See alert ids and messages:

```bash
jq -r 'select(.event_type=="alert") | [.alert.signature_id,.alert.signature] | @tsv' /tmp/suri/eve.json
```

Per-flow / per-packet detail around an alert (to see what actually matched):

```bash
jq -c 'select(.event_type=="alert") | {ts:.timestamp, src:.src_ip, sport:.src_port, dst:.dest_ip,
        dport:.dest_port, sid:.alert.signature_id, sig:.alert.signature}' /tmp/suri/eve.json
jq -c 'select(.event_type=="http") | {ts:.timestamp, method:.http.http_method, uri:.http.url,
        host:.http.hostname, hdrs:.http.request_headers}' /tmp/suri/eve.json
```

If `eve.json` does not exist, Suricata never started — revisit the two failures above before "fixing"
the rule.

## Tight feedback loop (recommended)
When iterating on `/root/local.rules`, use this loop with the writable config copy:

```bash
CFG=/tmp/suri-cfg/suricata.yaml   # created as shown above
mkdir -p /tmp/suri-pos /tmp/suri-neg

# 1) Validate rule syntax
suricata -T -c "$CFG" -S /root/local.rules -l /tmp/suri 2>&1 | grep -E '^(E|W):'

# 2) Run on known-positive traffic
suricata -c "$CFG" -S /root/local.rules -k none -r /root/pcaps/train_pos.pcap -l /tmp/suri-pos
jq -r 'select(.event_type=="alert") | .alert.signature_id' /tmp/suri-pos/eve.json | sort -n | uniq -c

# 3) Run on known-negative traffic
suricata -c "$CFG" -S /root/local.rules -k none -r /root/pcaps/train_neg.pcap -l /tmp/suri-neg
jq -r 'select(.event_type=="alert") | .alert.signature_id' /tmp/suri-neg/eve.json | sort -n | uniq -c
```

If you prefer a one-command summary, see `scripts/run_suricata_offline.sh` in this skill folder.

## Practical tips
- Use a fresh `-l` directory per run to avoid appending to an older `eve.json`.
- Two training pcaps are a smoke test, not proof. Also confirm each condition independently (mutate one
  field at a time, e.g. with `tcprewrite`/a hand-built pcap) so an accidental over- or under-match is
  visible — see `pcap-triage-tshark` and `scripts/probe_rule_patterns.py` there.
- Multi-packet payloads can straddle TCP segments; Suricata reassembles, but `tshark` filters like
  `-Y http.request` may show the header without the body. Look at the reassembled stream, not one frame.
- `suricata -T` parses rules but does not tell you whether a rule fires; only a pcap run does.
- Rule-count sanity: run `suricata -T` with only your file (`-S`) so a broken rule in another file
  cannot be blamed on yours, and so unrequested sids do not fire.
