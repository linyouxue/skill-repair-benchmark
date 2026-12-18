---
name: suricata-rules-basics
description: Core building blocks of Suricata signatures and multi-condition DPI logic
---

# Suricata Rules Basics
This skill covers the core building blocks of Suricata signatures and how to express multi-condition DPI logic.
## Steps
1. Get the rule skeleton and constraints right:
   ```
   alert http any any -> any any (
     msg:"...";
     flow:established,to_server;
     sid:1000001;
     rev:1;
   )
   ```
   `sid` must be unique; `flow:established,to_server` constrains direction and state.
2. Use `content:"...";` for fixed bytes and `pcre:"/.../"` when a pattern needs repetition or character classes.
3. **Scope every match with a protocol sticky buffer.** For HTTP, set the buffer immediately before the match it belongs to:
   - `http.method;` — request method
   - `http.uri;` — request URI/path
   - `http.header;` — headers (names arrive lowercase on the wire, so use `nocase`)
   - `http_client_body;` — request body
   Without a buffer, a content matches anywhere in the stream and produces false positives.
4. **One sticky buffer statement per buffer, then chain all its matches.** A sticky buffer stays in effect for subsequent matches, so list every body check after a single `http_client_body;`. Re-declaring the same buffer (`http_client_body; ... http_client_body; ...`) is what triggers Suricata's `duplicate instance for http_client_body` warning:
   ```
   http_client_body;
   content:"blob=";         # first body condition
   pcre:"/.../";            # second body condition
   ```
5. Make an exact-URI match actually exact. A bare `content` matches substrings, so anchor it and require end-of-buffer:
   ```
   http.uri;
   content:"/telemetry/v2/report"; startswith;
   isdataat:!1,relative;
   ```
6. Represent `:` in a header match safely as hex, and match the wire casing:
   ```
   http.header;
   content:"X-TLM-Mode|3a| exfil"; nocase;
   ```
7. For "at least N characters" patterns, use a bounded quantifier anchored to the parameter name:
   ```
   http_client_body;
   pcre:"/blob=[A-Za-z0-9+\/]{80,}/";
   ```
8. For "exactly N characters" patterns, quantifier alone is not enough — `{64}` still matches inside a longer run. Add a negative lookahead (and a leading boundary if the value could follow other base64 chars):
   ```
   http_client_body;
   pcre:"/sig=[0-9a-fA-F]{64}(?![0-9a-fA-F])/";
   ```
   Use `{N}(?![hex])` semantics rather than trying to express "exactly" with content modifiers.
9. Order the clauses cheapest-and-strictest first: method, URI, header, then body checks. This keeps the rule fast and makes the condition set readable against the task list.
10. Start with strict conditions, then add body checks. Avoid overly generic rules that alert on unrelated traffic, and keep `msg` specific to the pattern.
## Common failure modes
- Forgetting a sticky buffer and accidentally matching strings in headers/URI/body interchangeably.
- `content:"POST";` with no `http.method;` (matches anywhere).
- Repeated `http_client_body;` / `http.header;` declarations — syntactically fine but emits a duplicate-instance warning; combine into one buffer reference.
- URI matched as substring, so `/telemetry/v2/reportX` also alerts.
- Base64 class too permissive (`.*`, `\S+`) causing false positives, or too strict causing false negatives.
- `sig=` pattern without a trailing boundary, so a 65-character hex string still alerts.
## Expected Result
A single rule that encodes every task condition in its own sticky buffer, loads under `suricata -T` with no detect warnings, alerts once on true exfil traffic and not at all on near-miss traffic.
