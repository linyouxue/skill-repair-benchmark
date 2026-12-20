---
name: suricata-rules-basics
description: Core building blocks of Suricata signatures, HTTP sticky buffers and multi-condition DPI logic
---

# Suricata Rules Basics

This skill covers the core building blocks of Suricata signatures and how to express multi-condition DPI logic.

## Rule anatomy
A typical alert rule looks like:

```
alert <proto> <src> <sport> -> <dst> <dport> (
  msg:"...";
  flow:...;
  http.method; content:"...";
  http.uri; content:"...";
  http.header; content:"...";
  http.request_body; pcre:"/.../P";
  sid:<your-sid>;
  rev:1;
)
```

Key ideas:
- `sid` is a unique rule id. `rev` is the rule revision.
- Use `flow:established,to_server` to constrain direction/state for client-to-server requests.
- Signature matches are evaluated as one chain of `content`/`pcre`/`isdataat`/`byte_*` primitives, with
  the sticky buffers switching which buffer each subsequent primitive reads. Keep the cheap, most
  selective literals (`http.method`, `http.uri`, `http.header`) before body regexes; Suricata picks a
  fast pattern from the content matches regardless of order.
- Use `any any -> any any` for HTTP detection — Suricata resolves the real ports from the protocol layer.

## Content matching
- `content:"...";` matches fixed bytes (case-sensitive by default).
- `nocase;` makes a content (or `pcre`) match case-insensitive.
- Fast pattern selection: Suricata picks one content string as the fast pattern. Keep at least one
  distinctive literal early (`content:"/known/fixed/path";` style) so the costly PCRE work is rare.
- Escape characters that break rule parsing. `:` is usually fine, but `|3a|` inside `content:"...";`
  (hex block) is the bullet-proof way to express it and is easy to eyeball.
- Use `|XX|` hex blocks for non-printable bytes, e.g. `content:"a|0d 0a|b";`.

## Sticky buffers (protocol aware)
For application protocols (e.g., HTTP), always switch to protocol-specific buffers so you never match
unrelated bytes in the TCP stream.

Common HTTP sticky buffers **in Suricata 7**:

| Buffer | What it holds |
| --- | --- |
| `http.method` | request method (`POST`, `GET`, ...) |
| `http.uri` | request URI (path + query) |
| `http.uri.raw` | raw/un-normalized URI |
| `http.header` / `http.header.raw` | all request headers, one buffer |
| `http.request_line` | full request line |
| `http.host` / `http.user_agent` / `http.referer` / `http.cookie` | individual parsed headers |
| **`http.request_body`** | **HTTP request body** (the current name) |
| `http.client_body` / `http_client_body` | legacy spelling(s) of the request body (see below) |
| `http.response_body` | response body (only valid with `flow:to_client`) |
| `file.data`, `file_data` | file/data buffer of the current protocol parser — for HTTP this is body/file content, but it depends on the parser; prefer `http.request_body` when you mean the request body |

Watch out:
- Slash escaping: inside a PCRE the `/` delimiter must be written `\/`, but inside a Markdown/shell
  snippet written as `\/` it can end up double-escaped. If a pattern silently never matches, print the
  rule back (`grep pcre /root/local.rules`) and check the escapes.
- `http_client_body` (single underscore) is the legacy spelling and is **not** the current buffer name.
  On Suricata 7 it may still be accepted as an alias, but rules written that way have produced
  `W: detect: duplicate instance for http_client_body` — a warning that is easy to misread as a broken
  rule. Use `http.request_body` in new rules.
- Every sticky buffer line starts a **new** match context; a `content`/`pcre` applies to the most recent
  buffer. Repeated `http.request_body;` + `content` + `pcre` chains are legal (each starts a fresh match)
  and normally produce no warnings.
- Never match HTTP fields with bare `content` (no sticky buffer): the match falls back to the raw TCP
  payload and will hit bodies, retransmissions or unrelated packets.

## Exact values vs contains

**Exact HTTP method**
```
http.method; content:"POST";
```

**Exact URI/path** — `content` alone is a substring, so `/x/known/fixed/path/extra` would also hit.
Anchor it:
```
http.uri; content:"/known/fixed/path"; startswith; isdataat:!1,relative;
```
`startswith` pins the content to offset 0 of the buffer; `isdataat:!1,relative;` asserts that the match
ends exactly where the buffer ends too (pattern `!1` = "one byte past the end must not exist"), i.e. no
trailing bytes. That works only when the request truly carries no query string.
When a query string is possible, anchor with a PCRE that allows `?…`:
```
http.uri; pcre:"/^\/known\/fixed\/path(?:\?|$)/";
```
(`/api/known/fixed/path` and `/known/fixed/path/extra` both fail this because of the `^` and the
`(?:\?|$)` tail.)
Always confirm which of `http.uri` / `http.uri.raw` your build populates by testing against a pcap.

**Exact string lengths** — `{64}` in PCRE means "at least 64" when it can be extended by following
characters, so `key=[0-9a-fA-F]{64}` also matches a 65-hex value. Add a guard for a following character
of the same class (and for a preceding alphanumeric so a `xkey=` prefix does not hit):

```
http.request_body; pcre:"/(?<![0-9A-Za-z])key=[0-9a-fA-F]{64}(?![0-9A-Za-z])/P";
```
Group and anchor to your parameter separators when you control the format:
```
http.request_body; content:"key="; pcre:"/(?:^|&)key=[0-9a-fA-F]{64}(?:&|$)/P";
```
For a whole buffer of known length, `bsize:<n>;` or `bsize:<min>,<max>;` is a cheap exact length test on
that buffer (it measures the whole sticky buffer, not a substring, so it suits bodies that carry a single
value such as a JSON or plain-text token). Measure the real buffer first — e.g. print the body length from
the pcap with `tshark ... -e http.content_length` or inspect it with `-x`.

## Regex (PCRE) notes
- PCRE is matched against the current sticky buffer only if it appears after that buffer.
- Flags: `/P` = libpcre2 JIT (add it to every regex), `/i` = case-insensitive, `/R` = relative match
  offset, `/B` = match against the raw (un-normalized) buffer, `/U` = URI normalization, `/W` = body
  normalization. Flag availability/semantics vary by version — if a flag is unknown, `suricata -T` says so.
- Negative lookarounds `(?<!...)`, `(?!...)` are supported and are the clean way to pin exact lengths
  and parameter boundaries.
- Prefer bounded quantifiers and a tight character class over `.*`; `.*` across a large body is a
  performance and false-positive hazard.

## Case sensitivity of header names and values
HTTP header names are case-insensitive, and captured traffic may carry lowercase (`x-my-header: v`)
while the requirement is written with canonical casing (`X-My-Header: v`). `http.header` content is
case-sensitive unless you say otherwise:

```
http.header; content:"X-My-Header|3a| value"; nocase;
```
Anchoring a whole header line matters when one value is a prefix of another (`v` vs `v-longer`); a PCRE
with `m` gives you per-line `^`/`$`:
```
http.header; pcre:"/(?im)^x-my-header[ \t]*:[ \t]*value[ \t\r]*$/";
```

## Negation and absence checks
- `negated_content` syntax is `content:!"...";` — combines with the previous match in the same buffer.
- To assert a value ends where it should, `isdataat:!1,relative;` after a match is usually cheaper
  than a lookahead.
- `byte_test` / `byte_math` are for numeric or fixed-offset checks; `dsize`/`bsize` for buffer lengths.

## Practical tips
- Start with strict conditions (method/path/header), then add body checks.
- Avoid overly generic rules that alert on unrelated traffic; anchor params and pin lengths.
- Keep one rule per sid; reserve the requested `sid` for the final answer and use throwaway sids plus a
  separate rules file for experiments.
- Group related matches on one line per condition (`http.request_body; content:"..."; pcre:"...";`) so the
  chain reads top-down.
- After editing, validate with `suricata -T` (see the `suricata-offline-evejson` skill) — a rule that
  only "looks right" frequently fails to load.

## Common failure modes
- Using `http_client_body` on Suricata 7 and mistaking its deprecation warning for a real error, or
  abandoning a correct rule because of it.
- `content:"POST";` without `http.method;` — it will match a body that contains the word POST.
- Substring URI match (`content:"/a/b";`) that also fires on `/x/a/b/…`.
- `{64}` treated as exact when it is not; 65-hex or 64-hex-plus-letter values pass.
- Matching a Base64 value with the wrong character class: real bodies are often URL-encoded, so `+`, `/`
  and `=` may appear as `%2B`, `%2F`, `%3D`. Decide which form your rule must match and allow `=`
  padding explicitly.
- Assuming `[A-Za-z0-9+/]{80,}={0,2}` means "at least 80 characters including padding". It does not:
  without padding the greedy class consumes everything and `={0,2}` matches empty, so it behaves like
  `{80,}`; with padding the class stops before the `=`, so an 80-character value that ends in `==`
  **fails**. Count the total with a lookahead instead:

  ```
  http.request_body; pcre:"/(?<![0-9A-Za-z+\/])data=(?=[A-Za-z0-9+\/=]{80})[A-Za-z0-9+\/]+={0,2}/P";
  ```
  and verify the boundary (79 / 80 / 81 characters, with and without padding) before trusting it — see
  `scripts/probe_rule_patterns.py` in the `pcap-triage-tshark` skill.
- Assuming the positive and negative captures differ only in the field named in the prompt. Check
  every condition and generate your own boundary probes instead of trusting two training pcaps.
