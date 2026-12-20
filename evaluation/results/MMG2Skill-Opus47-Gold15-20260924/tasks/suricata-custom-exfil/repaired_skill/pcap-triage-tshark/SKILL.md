---
name: pcap-triage-tshark
description: Fast workflow to inspect PCAPs and extract protocol-level details using tshark
---

# PCAP Triage with tshark
This skill shows a fast workflow to inspect PCAPs and extract protocol-level details.
## Steps
1. List the capture files and then dump all HTTP traffic:
   ```bash
   ls -l /root/pcaps/
   tshark -r file.pcap -Y http
   ```
2. Narrow to the request of interest by method:
   ```bash
   tshark -r file.pcap -Y 'http.request.method == "POST"'
   ```
3. Print the useful HTTP fields in one pass so method, path, headers and body size are visible together:
   ```bash
   tshark -r file.pcap -Y http.request \
     -T fields -e frame.time -e ip.src -e tcp.srcport \
     -e http.request.method -e http.request.uri -e http.content_length
   ```
4. Dump the raw request bytes to see exact body layout and header casing (header names arrive lowercase on the wire):
   ```bash
   tshark -r file.pcap -Y http -x
   ```
5. If a request/response conversation needs full context, follow the stream (adjust index):
   ```bash
   tshark -r file.pcap -z follow,tcp,ascii,0
   ```
6. Diff the positive and negative captures to isolate the true discriminator before writing any rule (byte-identical except one field is the ideal case):
   ```bash
   cmp -l /root/pcaps/train_pos.pcap /root/pcaps/train_neg.pcap | head
   ```
## Practical tips
- Start broad (`-Y http`), then narrow to one flow/stream.
- Confirm where strings live (headers vs body vs URL query) — this determines which sticky buffer the rule needs.
- Keep notes about invariant parts vs variable parts.
- Header names are case-insensitive in HTTP but match literally in Suricata, so decide whether a case-insensitive modifier is needed.
## Expected Result
A complete picture of each request: method, exact URI, header set, and the raw body layout (`v=2&blob=...&src=telemetry&sig=...&pad=000`), plus a clear statement of what differs between positive and negative traffic.
