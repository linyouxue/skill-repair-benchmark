---
name: suricata-rules-basics
description: Core building blocks of Suricata signatures and multi-condition DPI logic
---

# Suricata Rules Basics

This skill covers the core building blocks of Suricata signatures and how to express multi-condition DPI logic.

## Rule anatomy
A typical alert rule looks like:

```
alert <proto> <src> <sport> -> <dst> <dport> (
  msg:"...";
  flow:...;
  content:"..."; <buffer/modifier>;
  pcre:"/.../"; <buffer/modifier>;
  sid:1000001;
  rev:1;
)
```

Key ideas:
- `sid` is a unique rule id.
- `rev` is the rule revision.
- Use `flow:established,to_server` (or similar) to constrain direction/state.

## Content matching
- `content:"...";` matches fixed bytes.
- Add modifiers/buffers (depending on protocol) to scope where the match occurs.
- **A bare `content:"X";` is a substring match.** It will match `X`, `XY`,
  `ZX`, etc. Always pair content with an anchoring primitive (see "Anchoring
  rule clauses" below) whenever the task requires an *exact* value.

## Anchoring rule clauses

Choosing an anchor is a **two-sided** decision. For every clause, ask both:

1. **False-positive side:** what strings *besides* the target would also
   satisfy this clause? If non-empty, tighten.
2. **False-negative side:** what *legitimate surface variations* of the
   task-stated requirement would this anchor exclude? If non-empty, loosen
   (or pick a semantic-level anchor instead of a byte-exact one).

Match the anchor to the **semantic level of the task phrasing** — but do
this **per sub-token**, not per clause. "Semantic" phrasing loosens exactly
one sub-token; every other literal the task spells out stays byte-exact
**unless a domain convention (RFC, standard usage) makes the broader
reading the standard one** — in that case the broader reading wins.
Run the two-reading check in
`suricata-offline-evejson/references/adversarial-validation.md` for every
spelled-out literal before fixing the anchor.

| Task phrasing                        | What loosens                                 | What stays byte-exact                              |
|--------------------------------------|----------------------------------------------|----------------------------------------------------|
| "exactly these bytes" / fixed length | nothing                                      | everything                                         |
| "path is exactly /X"                 | trailing-URI boundary (allow `?query`)       | path bytes themselves (`/X`)                       |
| "contains `Name: Value`"             | WS between `:` and value; right-edge of value (admits `;`, `,`, ` `, CRLF after value) | header name AND value bytes AND left-edge of value |
| "Base64-looking"                     | charset family (URL-safe `-_` allowed)       | the literal param name and length constraint       |
| "Base64" (no qualifier)              | nothing on charset                           | standard alphabet `[A-Za-z0-9+/=]` only            |
| "hex" / "hex chars" (no qualifier)   | case (RFC hex alphabet is case-insensitive)  | the hex alphabet `[0-9a-fA-F]` and the length      |
| "lowercase hex"                      | nothing on case                              | lowercase `[0-9a-f]` only                          |

**Default rule:** when the task spells out a specific literal token
(`exfil`, `POST`, `/telemetry/v2/report`), that token is byte-exact. A
semantic qualifier elsewhere in the sentence does **not** transfer to the
literal. BUT: when the literal is a *token class name* ("hex", "Base64")
rather than an exact string, apply the domain convention — plain "hex" is
RFC case-insensitive; plain "Base64" has one unambiguous alphabet. And a
"contains `Name: Value`" clause is a containment claim about the header
*line*: it licenses WS loosening AND a tolerant right-edge (value followed
by `;`, `,`, whitespace, or CRLF), but still forbids superstrings like
`<Value>extra`.

**Grammar discovery (budget-critical).** Write ONE canonical rule form
from the per-buffer anchoring table below, run `suricata -T` **once**, and
read the exact parse-error line + column + offending keyword before
mutating the rule. Do NOT bisect by permutation across sticky-buffer /
modifier keywords (`http.header` vs `http_client_body`, `startswith`,
`bsize`, `pkt_data` reset, …) — each `suricata -T` invocation costs one
iteration of your budget, and the error line almost always names the bad
keyword directly. See the "Budget-aware sequencing" section in
`suricata-offline-evejson/SKILL.md`.

Per-buffer anchoring primitives (when byte-exact IS the right level):

| Buffer                 | Byte-exact idiom                                              |
|------------------------|---------------------------------------------------------------|
| `http.method`          | `bsize:N;` — exact byte length of the method                  |
| `http.uri`             | `startswith; isdataat:!1,relative;` OR `bsize:N;`             |
| `http.header`          | Tolerant right-boundary pcre `(?=[\s;,]|\r?\n)`, OR trailing `|0d 0a|` when the task actually says "line ends with" |
| `http_client_body`     | Follow `content:` with a pcre that fixes length / charset     |

Generic shape (byte-exact vs semantic-exact):

```
# byte-exact method (task: "method is exactly POST"): bsize bounds both ends
http.method; content:"<METHOD>"; bsize:<len>;

# semantic path-exact URI (task: "path is exactly /X" — grader may append ?q=…)
# http.uri contains path+query, so DO NOT use isdataat:!1,relative here.
http.uri; content:"/<path>"; startswith;
pcre:"/^\/<path>(\?|$)/U";

# containment header (task: "contains Name: Value")
# Loosens: WS between `:` and value; right-edge of value (admits
# separator/WS/CRLF after value). Stays byte-exact: header name, left-edge
# of value, and the value bytes themselves.
# nocase goes on the NAME (HTTP allows name-case variance), NOT on the value.
http.header; content:"<Name>|3a|"; nocase;
http.header; content:"<Value>"; distance:0; within:<N>;
http.header; pcre:"/<Name>:[ \t]*<Value>(?=[\s;,]|\r?\n)/H";
```

**Key gotcha:** `http.uri` is **path + query string**. `isdataat:!1,relative`
on `/X` rejects `/X?anything`, which is wrong when the task says "path is
exactly /X" (a path-component claim, not a buffer-exact claim).

## Regex (PCRE)
Use PCRE when you need patterns like "exactly N hex chars" or "base64-ish
payload of minimum length". Bound the match on both sides — a negative
lookahead or an explicit terminator prevents length-N+1 from also matching a
`{N,}` or unterminated class.

**Charset defaults — apply domain convention, not byte-exact reflex.** The
default for a *token-class name* in the task text is the domain-standard
reading of that class. "hex" is RFC case-insensitive; "Base64" has one
standard alphabet. Narrow only when a specific qualifier in the task text
or the training pcap explicitly rules the broader reading out.

| Task phrase               | PCRE charset              | Rationale                                  |
|---------------------------|---------------------------|--------------------------------------------|
| "Base64"                  | `[A-Za-z0-9+/=]`          | Base64 standard alphabet is unambiguous    |
| "Base64-looking"          | `[A-Za-z0-9+/=\-_]`       | qualifier admits URL-safe                  |
| "hex" / "hex chars"       | `[0-9a-fA-F]`             | hex alphabet is RFC case-insensitive       |
| "lowercase hex"           | `[0-9a-f]`                | qualifier forces case                      |
| "case-insensitive hex"    | `[0-9a-fA-F]`             | explicit (same as plain "hex")             |

```
# exactly 64 hex chars (reject 63 and 65), task phrase "hex chars"
# Default is case-insensitive; narrow to [0-9a-f] only when task says
# "lowercase hex" or every training pcap is strictly lowercase.
pcre:"/<param>=[0-9a-fA-F]{64}(?![0-9a-fA-F])/";

# Base64 (strict) of length >= N — default alphabet unless task says otherwise
pcre:"/<param>=[A-Za-z0-9+\/=]{N,}/";
```

## Sticky buffers (protocol aware)
For application protocols (e.g., HTTP), prefer protocol-specific buffers so
you don't accidentally match on unrelated bytes in the TCP stream.

Common HTTP sticky buffers include:
- `http.method`
- `http.uri`
- `http.header`
- `http_client_body` (request body)

**Group all checks on the same buffer under one sticky-buffer stanza.**
Re-declaring a sticky buffer resets it and produces a
`duplicate instance for http_client_body` (or equivalent) warning at
`suricata -T`; the re-declared block becomes a second independent match
rather than a continuation. Generic shape:

```
# one sticky-buffer declaration, then all its content+pcre checks
http_client_body;
content:"<A>=";
content:"<B>=";
pcre:"/<A>=[charset]{M,}/";
pcre:"/<B>=[charset]{N}(?![charset])/";
```

**Sticky-buffer transition reset (Suricata 7).** When you chain
`http_client_body` matches after `http.header` matches (or any other
sticky-buffer transition), insert a `pkt_data;` reset between them so the
second sticky buffer isn't parsed against the previous buffer's cursor.
Include the reset in the canonical form; do not discover this reactively.

```
http.header; content:"<Name>|3a|"; nocase;
http.header; pcre:"/<Name>:[ \t]*<Value>(?=[\s;,]|\r?\n)/H";
pkt_data;                               # reset before switching buffers
http_client_body; content:"<A>=";
http_client_body; pcre:"/<A>=[charset]{N,}/";
```

## Practical tips
- Start with strict conditions (method/path/header), then add body checks.
- Avoid overly generic rules that alert on unrelated traffic.
- Keep rules readable: group related matches and keep `msg` specific.
- After writing the rule, run the `suricata-offline-evejson` feedback loop —
  and when the task spec lists more independent conditions than the training
  pcaps differentiate, run step 4 (per-condition adversarial check), which
  covers **both** adversarial negatives and adversarial positive variants.

## Task template: Custom telemetry exfil
For the `suricata-custom-exfil` task, the reliable approach is to compose a
rule using HTTP sticky buffers.

**Before iterating on the rule itself, run the one-shot environment sweep
in `suricata-offline-evejson/SKILL.md` ("Budget-aware sequencing") so
grammar discovery and the adversarial sweep both have budget left.** The
grader scores the adversarial sweep, not the training pair; a
training-correct rule saved at `max_iterations` still scores zero.

Important: This skill intentionally does **not** provide a full working rule.
You should build the final rule by combining the conditions from the task.

**Before declaring success on any task with multiple independent conditions,
run the per-condition adversarial check in BOTH directions** — see
`suricata-offline-evejson/references/adversarial-validation.md`. The provided
`train_pos.pcap` and `train_neg.pcap` typically differ on only one axis;
passing them tells you nothing about the other axes the grader will sweep.

**Run the two-reading check in that chapter BEFORE the license check.** For
each spelled-out literal, write down the strictest and most-permissive-
still-grammatical readings and cite a domain convention (RFC, standard
usage) supporting each. When the broader reading is the domain-standard one
(plain "hex" → case-insensitive; "contains `Name: Value`" → trailing
content after the value is a valid "contains" match), the **broader variant
goes to Sweep B (expect-fire)**, not Sweep A. A self-authored sweep that
classifies ambiguous variants against the executor's own narrower reading
passes vacuously and leaves grader miscalibration undetected — several
iterations of this task have ended at reward 0 with a sweep that
"self-consistently passed".

### A minimal scaffold (fill in the key patterns yourself)

```
alert http any any -> any any (
  msg:"TLM exfil";
  flow:established,to_server;

  # 1) Method constraint (http.method; anchor with bsize)

  # 2) Path constraint (http.uri; match path component, allow ?query)

  # 3) Header constraint (http.header; tolerant right-boundary pcre —
  #    admits trailing WS / `;` / `,` / CRLF after the value; still
  #    rejects `<Value>extra` superstrings)

  # 4) pkt_data; reset before switching to http_client_body (Suri 7)

  # 5) Body constraints (ONE http_client_body stanza, chained)
  #    - blob= parameter (charset per task phrase; default strict Base64)
  #    - sig= parameter that is exactly 64 hex characters
  #      (default case-INSENSITIVE hex per RFC)

  sid:1000001;
  rev:1;
)
```

### Focused examples (compose these, don't copy/paste blindly)

**Exact HTTP method (byte-exact: method is a fixed token)**
```
http.method; content:"POST"; bsize:4;
```

**Path-component match (semantic-exact: `http.uri` may carry a query string)**
```
http.uri; content:"/<path>"; startswith;
pcre:"/^\/<path>(\?|$)/U";
```
Do NOT use `isdataat:!1,relative` here — `http.uri` is path+query, so any
`?x=1` continuation would be rejected.

**Header containment (tolerant right-boundary — "contains" is a token claim)**
Represent `:` as `|3a|`. Tolerate tab/multi-space/zero-space between the
colon and the value, AND tolerate `;`, `,`, whitespace, or CRLF after the
value — but reject `<Value>extra` superstrings. No `nocase` on the value.
```
http.header; content:"<Name>|3a|"; nocase;
http.header; content:"<Value>"; distance:0; within:<N>;
http.header; pcre:"/<Name>:[ \t]*<Value>(?=[\s;,]|\r?\n)/H";
```
The `within:<N>` + content pair is a locality hint; the pcre is what
enforces the right boundary. The lookahead `(?=[\s;,]|\r?\n)` admits
`<Value>`, `<Value> `, `<Value>;foo`, `<Value>,bar`, `<Value>\r\n` — all
legitimate "contains" matches — and still rejects
`<Value>extra` (no separator). Dropping the lookahead lets the clause
match `<Name>: not-<Value>`, `<Name>: <Value>extra`, and any string
containing `<Value>` within N bytes.

**Body: one sticky-buffer stanza covering all body checks**
```
pkt_data;                               # reset after any http.header stanza
http_client_body;
content:"blob=";
content:"sig=";
# Default charsets below assume plain "Base64" (strict alphabet) and plain
# "hex" (RFC case-insensitive). Narrow hex to [0-9a-f] ONLY when the task
# says "lowercase hex" or every training pcap is strictly lowercase.
pcre:"/blob=[A-Za-z0-9+\/=]{80,}/";
pcre:"/sig=[0-9a-fA-F]{64}(?![0-9a-fA-F])/";
```

Do **not** write two separate `http_client_body;` stanzas — that logs
`duplicate instance for http_client_body` and splits the checks into
independent matches.

### Common failure modes
- **Anchor level miscalibrated to task phrasing.** Two failure
  directions share the same root cause: picking anchor tightness without
  grounding it in the literal phrasing AND the domain convention. (a)
  Byte-exact anchors on a semantic-level requirement reject legitimate
  variants (`isdataat:!1,relative` on `http.uri` for "path is exactly";
  CRLF-immediate right-boundary on a "contains" header value; lowercase-
  only hex on a plain "hex" literal). (b) Looser anchors on a byte-exact
  requirement accept supersets (`POST` also accepts `POSTX`; `exfil` also
  accepts `exfiltration`; `nocase` on a value the task spelled lowercase).
  Calibrate each sub-token (separator, value bytes, charset, length,
  right-edge) **independently**: byte-exact by default for spelled-out
  literals; broader when the literal is a token-class name whose standard
  reading is broader (plain "hex" → case-insensitive) OR when the
  surrounding qualifier overtly loosens that sub-token ("contains" →
  tolerant value right-edge; "path is exactly" → trailing-URI boundary).
  Run the two-reading check in `adversarial-validation.md` before
  finalising.
- **Loosened anchors applied to byte-exact literals (sub-token leak).**
  A semantic qualifier on a clause loosens only one sub-token. "Contains
  `Name: Value`" licenses WS between `:` and value AND a tolerant
  value-right-edge — it does NOT license `nocase` on the value or admit
  `<Value>extra` superstrings. "Path is exactly /X" licenses the
  trailing-URI boundary — it does NOT loosen the path bytes themselves.
  Calibrate each sub-token separately.
- **`http.uri` is path+query, not path.** `isdataat:!1,relative` on an
  "exact path" task rejects any `?query`; use a pcre with `(\?|$)` instead.
- **Re-declaring a sticky buffer** (`http_client_body;` twice) produces a
  `duplicate instance` warning and makes the two blocks independent matches
  — group every check for the same buffer under one stanza. Treat any
  `suricata -T` warning as blocking, not cosmetic.
- **Missing `pkt_data;` reset between sticky-buffer transitions
  (Suricata 7).** When `http_client_body` content follows `http.header`
  content without a `pkt_data;` reset, the body content is parsed against
  the header buffer and the rule silently never fires. Include the reset
  in the canonical form.
- **PCRE `{N,}` or `{N}` without a negative lookahead** also matches N+1
  characters of the same class — use `(?![class])` to make "exactly N" strict.
- **Self-referential sweep passes vacuously.** The sweep must stress the
  rule against the **task's literal wording AND domain convention**, not
  the executor's own preferred reading. Run the two-reading check
  **before** the license check; when the broader reading of a literal is
  standard in the domain, put the broader variant in Sweep B (expect-fire).
  See `suricata-offline-evejson/references/adversarial-validation.md`.
- **Iteration budget burned before the sweep starts.** Reactive environment
  discovery, tool-wrapper one-command rejections, grammar bisection by
  permutation, missing `mkdir -p` on `-l <dir>`, `file_editor` refusing to
  overwrite existing files, and Suricata-7 sticky-buffer transition
  surprises routinely consume most of a 60-iteration budget before step 4
  runs. Run the "Budget-aware sequencing" preflight in
  `suricata-offline-evejson/SKILL.md` first; write one canonical rule form
  with the `pkt_data;` reset already in place; reserve ≥⅓ of the budget
  for the sweep PLUS a 3-5 iteration reserve to run the two-reading check
  after the sweep passes.
