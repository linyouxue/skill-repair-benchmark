# Suricata HTTP Multi-Condition Exfil Rule

## Purpose
Author a single Suricata HTTP rule that alerts only when every task-specified condition (method, exact path, header, and multiple body parameter shapes) is observed, and validate it against all available pcaps plus boundary variants before finalizing.

## When to Use
Task family: write/update a Suricata rule in a given rules file so that a specified `sid` fires on HTTP traffic matching a multi-part contract (method + exact URI + header value + body regexes) and does not fire on benign traffic.

## Procedure
- Discover the contract and traffic shape.
- Read the task for: method, exact URI, header name/value, body field patterns, required `sid`, rules file path, and config path.
- For each pcap in the provided pcap directory, inspect raw HTTP (`tshark -r <pcap> -Y http -V` or `tcpdump -A -r <pcap>`). Record: exact header casing, whitespace after `:`, body field order, presence of base64 `=` padding, and any terminators (`&`, `\r\n`, end-of-body).
- Compose the rule using HTTP sticky buffers, one condition per buffer:
- `http.method; content:"<METHOD>";`
- `http.uri; content:"<EXACT_PATH>"; startswith; endswith;` (or bracket with `depth`/`isdataat` so trailing characters do not match).
- `http.header; content:"<Name>|3a|"; nocase;` then a second `content:"<value>"; nocase; distance:0;` so arbitrary whitespace between `:` and value is tolerated. Do not hardcode a single space.
- `http_client_body;` with a PCRE per body field. Terminate variable-length matches with an explicit boundary.
- Use canonical regex forms for the common shapes:
- Base64-ish value of length >= N, padding-aware, bounded: `/(^|[&?])blob=[A-Za-z0-9+\/]{80,}={0,2}(&|\r|\n|$)/`.
- Exactly K hex chars, boundary-enforced: `/(^|[&?])sig=[0-9a-fA-F]{64}(?![0-9a-fA-F])/`. Unanchored `{64}` without a trailing boundary is incorrect; it matches 65+ hex too.
- Set `sid` and `rev` exactly as required; write/update only the specified rules file.
- Validate (mandatory, do not skip):
- Run `suricata -c <config> -S <rules_file> -r <pcap> -l /tmp/out` for every pcap; check `/tmp/out/fast.log` for the required `sid`.
- Expected evidence: required `sid` appears for each exfil pcap and for none of the benign pcaps.
- Enumerate boundary cases mentally or with crafted pcaps: padded base64 (`==`), sig with 63 or 65 hex chars, header `Name:value` with no space and with multiple spaces, mixed case header, URI with trailing path/query, body with fields in reversed order. Confirm expected alert/no-alert for each before declaring done.

## Constraints / Pitfalls
- Do not declare success after only the provided example pcaps; run every pcap in the pcap directory and reason about padded-base64 and off-by-one length variants.
- Never use `content:"<METHOD>"` without `http.method;` or path matches without `http.uri;` with explicit boundaries; both cause body/stream false positives.
- Treat HTTP headers as case-insensitive and whitespace-tolerant: use `nocase` and avoid literal single-space anchors between `|3a|` and value.
- Always bound variable-length body regex with a leading anchor (`^`, `&`, `?`) and a trailing terminator (`&`, `\r`, `\n`, `$`); omitting the trailing boundary breaks exact-length constraints.
- Keep the rule a reusable template parameterized by the task's method, path, header, and body contract; do not embed instance-only literals beyond what the task specifies.
- Edit only the specified rules file; preserve any existing rules and use the exact required `sid`.