---
name: pcap-triage-tshark
description: Fast workflow to inspect PCAPs and extract protocol-level details using tshark
---

# PCAP Triage with tshark

This skill shows a fast workflow to inspect PCAPs and extract protocol-level details, then diff a
positive capture against a negative one so you know exactly which fields a rule must key on.

> Run `tshark` without `2>/dev/null` the first time: permission/interface errors and dissector warnings
> are real signal, and hiding them turns an empty result into a mystery.

## Quick filters
List HTTP traffic:

```bash
tshark -r file.pcap -Y http
```

Filter by method or host:

```bash
tshark -r file.pcap -Y 'http.request.method == "POST"'
tshark -r file.pcap -Y 'ip.addr == 10.0.0.2'
```

Count requests/responses:

```bash
tshark -r file.pcap -Y http.request -T fields -e frame.number | wc -l
```

## Inspect requests
Print useful HTTP fields (single-quote the whole display filter; keep the field expression on one line
so shell escaping does not mangle it):

```bash
tshark -r file.pcap -Y http.request -T fields \
  -e frame.time_epoch -e ip.src -e tcp.srcport \
  -e http.request.method -e http.request.uri -e http.host -e http.content_length
```

All request headers in one go (values are separated by `\r\n` inside the field):

```bash
tshark -r file.pcap -Y http.request -T fields -e http.request.line
```
Filter for one header regardless of case:
```bash
tshark -r file.pcap -Y 'http.request.line matches "(?i)^content-type:"' -T fields -e frame.number -e http.request.line
```
(`matches` is a case-insensitive-by-default pcre2 operator; `contains` is literal and case-sensitive.)

## Get the request body
`-Y http` + `-x` shows one **frame** at a time, so a body split across TCP segments looks truncated or
missing. Get the reassembled payload instead:

```bash
# Whole reassembled client->server stream, as text
tshark -r file.pcap -Y http.request -T fields -e http.file_data
```
When `http.file_data` is empty (no file/body dissector attached), fall back to the stream:

```bash
tshark -r file.pcap -z follow,tcp,raw,0 | tr -d '\\\n' | xxd -r -p | head -c 2000
```

Or print just the body of the request frame(s), unsliced (`head -c` is better than `head -n` for counts):

```bash
tshark -r file.pcap -Y http -x | head -c 4000
```

## Body length and form/encoding traps
- `Content-Type: application/x-www-form-urlencoded` means `+`, `/`, `=` can legitimately appear as
  `%2B`, `%2F`, `%3D`. Decide whether the rule must match the encoded or the decoded form.
- Multi-value bodies use `&` separators (`k1=v1&k2=v2&k3=v3`); a "parameter" ends at `&`. Count
  what is between `=` and the next `&`, not to the end of the line.
- To count the characters of one parameter, extract it first:

```bash
tshark -r file.pcap -Y http.request -T fields -e http.file_data \
  | tr '&' '\n' | grep -E '^(blob|sig)=' | awk -F= '{print $1"\t"length($2)}'
```

## Diff a positive capture against a negative one
The fastest way to learn what the two captures really differ in (it is rarely only the field the prompt
names):

```bash
for f in /root/pcaps/train_pos.pcap /root/pcaps/train_neg.pcap; do
  echo "== $f"; tshark -r "$f" -Y http.request -T fields -e http.request.method \
    -e http.request.uri -e http.request.line -e http.file_data | tr '\t' '|'
done
```
Then diff the two outputs (`diff <(...) <(...)` or save each to a file). Also check:
- paths that are *similar* (same path with a trailing segment or a different prefix);
- header name case (`x-my-header` vs `X-My-Header`) and whitespace after `:`;
- whether the body was just URL-encoded;
- methods other than POST (`GET`, `PUT`) present in the capture;
- any second HTTP request in the same capture.

## Build your own probes
Two training pcaps cannot prove a rule is *exact*. Construct boundary captures (one field mutated at a
time: 79/80/81-char values, 63/64/65-hex values, extra path suffix, header value `v` vs a longer value
sharing the same prefix)
and replay them. `scripts/probe_rule_patterns.py` in this skill folder checks candidate PCREs against
those edge cases before you touch Suricata.

## Follow a TCP stream
To view a request/response conversation:

```bash
tshark -r file.pcap -z follow,tcp,ascii,0
```

Change the stream index (`0`) if there are multiple streams; `-q -z follow,...` suppresses the per-frame
output and prints only the stream.

## Export payload bytes
If you need raw bytes for tricky parsing, use `-x`:

```bash
tshark -r file.pcap -Y http -x
```
For machine parsing prefer `-T fields -e data` on a specific `tcp.payload`, or `-T json`:

```bash
tshark -r file.pcap -Y http.request -T json | head -c 4000
```

## Practical tips
- Start broad (`-Y http`), then narrow to one flow/stream.
- Confirm where strings live (headers vs body vs URL query) — that decides which Suricata buffer to use.
- Keep notes about invariant parts vs variable parts; those invariants become `content` anchors.
- If a field-based query returns nothing while `-Y http` shows traffic, the capture is probably
  mid-stream (no SYN) or split across segments — use stream following.
- `tshark -G fields | grep -i http\. | column -t` lists the available field names for your version.
- Prefer `-T fields` + `-e` over `-V`/`-x` when you need to compare values programmatically.
- If the request body is gzip/deflate encoded, decode it (`--export-objects`, or `xxd -r`/`gunzip`) before
  reasoning about lengths; Suricata's `http.request_body` can also be normalized (see `/W` in the
  `suricata-rules-basics` skill).

## Helper script
If you want a quick summary across a PCAP (method, uri, headers and body excerpt), use:

```bash
bash scripts/summarize_http_requests.sh /root/pcaps/train_pos.pcap
```
