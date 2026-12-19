# Per-condition adversarial validation (two-sided)

## Trigger

Read this chapter when the task spec enumerates N independent matching
conditions (method, URI, header, body format, length, charset, …) but the
provided training pcaps only distinguish positive from negative along fewer
than N axes. In that situation, "positive fires and negative is silent" is
compatible with rules that are wrong on any of the untested axes, and the
hidden grader almost always sweeps each condition in isolation **in both
directions** (negatives that violate exactly one condition; positives that
preserve task semantics but vary the surface form).

A rule is defensible only when **both** sweeps below pass AND the
**two-reading check** below has been applied to every spelled-out literal.
Passing only the negative sweep means the rule may be over-anchored and
will miss legitimate positive variants; passing only the positive sweep
means it may be under-anchored and will fire on legitimate negatives.
Passing both sweeps but skipping the two-reading check passes vacuously
when the skill's defaults themselves are miscalibrated against the
grader's convention — this has produced reward 0 with a self-consistent
17-pcap sweep in prior iterations of this task.

## Preflight / environment (budget-critical, do this before drafting the rule)

The sweep below only runs if you have iteration budget left when the rule
compiles. Do these preflight items in the first 2-3 iterations so the sweep
below is one `for` loop away once the rule is correct on the training pair:

1. **Probe writability/readability**, then build a shadow `suricata.yaml`
   in `/tmp` if the system config or its referenced
   `classification-file`/`reference-config-file` are unreadable to the
   current user. Pass `-c /tmp/suri.yaml` on every subsequent call.
2. **Always combine `mkdir -p <log-dir>` with the `suricata -l <log-dir>`
   call in the same shell command.** Suricata does not create its log
   directory; a missing dir produces no `eve.json` and is indistinguishable
   from "rule didn't match".
3. **Write the adversarial pcap generator stub to disk now**, with
   placeholders for each condition's mutation — don't wait until the rule
   compiles. See the runnable script further down.
4. **When `file_editor` refuses to overwrite an existing file**, delete it
   first (`rm -f <path>`) in a single setup call. Do not retry the write
   multiple times — each retry is a lost iteration.
5. **Reserve ≥⅓ of the iteration budget for the sweep itself** (≥20
   iterations on a 60-iteration run) PLUS a 3-5 iteration reserve after
   the sweep passes for the two-reading check below. If you hit the
   sweep-reserve threshold with train_pos firing and train_neg silent but
   the sweep not yet started, STOP polishing the rule and spend the
   remainder running the sweep — the grader scores the sweep, not the
   training pair.

Generic preflight shape (batched into one shell call where possible):

```bash
# writability / readability probe + shadow yaml + log dir + stub generator
test -w /path/to/local.rules || echo "rules file not writable; pick another"
test -r /etc/suricata/suricata.yaml || cat >/tmp/suri.yaml <<'YAML'
# Minimal shadow config. Point classification-file,
# reference-config-file, default-rule-path at writable or stub locations.
YAML
mkdir -p /tmp/adv /tmp/suri-pos /tmp/suri-neg
rm -f /tmp/adv/gen.py                 # force overwrite path for file_editor
test -f /tmp/adv/gen.py || cat >/tmp/adv/gen.py <<'PY'
# scaffolding; fill with Sweep A + Sweep B mutations below
PY
```

**Branch — tool wrapper rejects chained shell calls.** If the executor's
terminal tool enforces "one command per call" and rejects `;` / `&&` /
heredocs, write the preflight commands to a short shell script on disk
with `file_editor` (one write per file) and invoke it as a single command
(`bash /tmp/preflight.sh`). Do not fight the wrapper one iteration at a
time; each rejection is a lost iteration.

**Verification of preflight.** After the preflight batch, confirm:
`test -r /tmp/suri.yaml` (or the system yaml), `test -d /tmp/suri-pos`
(and `-neg`, `/tmp/adv`), and `test -f /tmp/adv/gen.py`. If any check
fails, re-run the missing step before drafting the rule; do not proceed to
rule iteration with preflight gaps, or you will rediscover them reactively
later at higher cost.

## Procedure

1. **Enumerate conditions AND transcribe literal phrasing.** List every
   independent condition C_1 … C_N from the task spec. For each C_i, copy
   the task's **exact words** verbatim — do not paraphrase. Classify each
   **sub-token** of C_i (separator, value, charset, length, right-edge)
   independently.

2. **Two-reading check — do this BEFORE the license check in Sweep B.**
   The license check (step 3b below) only tells you which mutations the
   task text *explicitly permits*. It does NOT catch cases where the task
   uses a token-class name (`hex`, `Base64`) or a containment verb
   (`contains`) whose *domain convention* is broader than the executor's
   byte-exact default. Those cases produce vacuous sweeps: the executor
   classifies the broader variant as Sweep-A-negative, the sweep
   "self-consistently passes", and the grader rejects the rule.

   For each spelled-out literal AND each token-class name in each
   condition, write down:

   - **(a) Strictest reading** — the narrowest set of byte sequences the
     phrase *could* refer to.
   - **(b) Most-permissive-still-grammatical reading** — the widest set
     the phrase can refer to without becoming ungrammatical English.
   - **(c) Domain convention** — one concrete citation (RFC, standard
     usage in the surrounding protocol/format) that supports either (a)
     or (b).

   Then apply the two-reading decision rule:

   - If the **broader reading (b) is the domain-standard one**, put the
     broader variant into **Sweep B (expect-fire)**. The narrower reading
     is suspect; do not assume it without pcap evidence.
   - If the **narrower reading (a) is the domain-standard one** (or the
     literal is a specific byte string with no token-class name), the
     broader variant goes into **Sweep A (expect-silent)** per the license
     check.
   - If the readings are genuinely ambiguous and no domain convention
     clearly favours either, add BOTH variants — the broader one to
     Sweep B and the narrower-only-rejecting one to Sweep A — so the
     sweep fails loudly on whichever reading the grader uses.

   **Worked two-reading table (illustrative, suricata-custom-exfil style):**

   | Literal / token-class in task              | Strictest reading          | Most-permissive reading                       | Domain convention                                             | Broader goes to |
   |--------------------------------------------|----------------------------|-----------------------------------------------|---------------------------------------------------------------|-----------------|
   | "exactly 64 hex chars" (`sig=` field)      | `[0-9a-f]{64}` lowercase   | `[0-9a-fA-F]{64}` mixed case                  | RFC 4648 §8: hex alphabet is case-insensitive; common usage emits uppercase for digests | **Sweep B** (expect alert on uppercase/mixed) |
   | "contains `X-TLM-Mode: exfil`"             | `X-TLM-Mode: exfil\r\n` byte-exact | header line with `exfil` as a token followed by WS / `;` / `,` / CRLF | HTTP header values are token/parameter lists (RFC 7230 §3.2); "contains" denotes token presence, not line termination | **Sweep B** (expect alert on `exfil;foo`, `exfil `, `exfil,bar`) |
   | "Base64" (no qualifier) in `blob=` field   | `[A-Za-z0-9+/=]` strict    | `[A-Za-z0-9+/=\-_]` URL-safe alt alphabet     | RFC 4648 defines TWO distinct alphabets; plain "Base64" refers to §4 (standard), URL-safe is §5 ("base64url") | **Sweep A** (expect silent on URL-safe) |
   | Literal `POST` (spelled out, byte-exact)   | `POST` exactly             | `post`, `Post`, …                             | HTTP method tokens are case-sensitive per RFC 7230 §3.1.1     | **Sweep A** (expect silent on case variants) |
   | Literal `exfil` (spelled out lowercase)    | `exfil` exactly             | `EXFIL`, `Exfil`                              | No RFC licenses case folding on an arbitrary header-value literal | **Sweep A** (expect silent on case variants) |

   Note how the worked rows invert prior iterations' defaults for "hex"
   and for the "contains" right-edge — those two rows have produced
   reward 0 when classified the other way.

3. **Diff the training pair.** Identify which conditions the provided
   `train_pos` / `train_neg` pair actually differ on. The axes they do NOT
   differ on are the ones at risk.

### Sweep A — adversarial negatives (false-positive side)

3a. **For each at-risk condition C_i**, define an adversarial negative that
    satisfies all other conditions but violates C_i. Examples of the pattern:
    - Method constraint → flip the method.
    - Exact path → use a prefix, a longer path, or a different path.
    - Header value → use a prefix or superstring of the target
      (`exfil` vs `exfiltration`, `not-exfil`).
    - Length → use length-1 and length+1.
    - Charset → substitute one out-of-class character (per the two-reading
      verdict above — e.g. URL-safe chars in a plain-Base64 blob).

### Sweep B — adversarial positive variants (false-negative side)

**License check (do this AFTER the two-reading check above, as a secondary
filter).** For each proposed mutation, write down the exact task-spec
phrase that permits this specific sub-token mutation. The "semantic"
qualifiers in the task text only loosen the specific sub-token they
modify; they do NOT interact with the two-reading verdict on token-class
names, which stands on its own.

| Task phrase in spec              | Licenses this sub-token mutation                                   | Does NOT license                              |
|----------------------------------|--------------------------------------------------------------------|-----------------------------------------------|
| "path is exactly /X"             | append `?query` / fragment after `/X`                              | changing the bytes of `/X`                    |
| "contains `Name: Value`"         | tab / multi-space / zero-space after `:`; trailing WS/`;`/`,`/CRLF after Value | case of `Value`; superstring of `Value`       |
| "Base64-looking"                 | URL-safe `-`, `_` in blob charset                                  | charset in a param name; length constraint   |
| "case-insensitive hex"           | uppercase hex digits (same as plain "hex" under domain convention) | wrong number of digits                        |
| Spec gives a lowercase literal   | — (no license)                                                     | uppercase version is Sweep-A, not Sweep-B     |
| Spec says plain "Base64"         | — (no license beyond standard alphabet)                            | URL-safe chars are Sweep-A, not Sweep-B       |
| Spec says plain "hex"            | per two-reading check: uppercase is RFC-standard                   | wrong number of digits                        |

**Worked license table (illustrative, suricata-custom-exfil style —
reflects the two-reading verdicts above):**

| Proposed variant                             | Verdict                      | Why                                                   |
|----------------------------------------------|------------------------------|-------------------------------------------------------|
| URI `/telemetry/v2/report?x=1`               | Sweep B (expect alert)       | "path is exactly" licenses `?query` continuation      |
| Header `X-TLM-Mode:\texfil` (tab)            | Sweep B (expect alert)       | "contains" licenses WS variants after `:`             |
| Header `X-TLM-Mode:  exfil` (2 spaces)       | Sweep B (expect alert)       | "contains" licenses WS variants after `:`             |
| Header `X-TLM-Mode: exfil;foo`               | Sweep B (expect alert)       | "contains" admits trailing content on value line      |
| Header `X-TLM-Mode: exfil ` (trailing WS)    | Sweep B (expect alert)       | "contains" admits trailing WS on value line           |
| Header `X-TLM-Mode: exfil,bar`               | Sweep B (expect alert)       | "contains" admits trailing content on value line      |
| sig with uppercase hex `A-F`                 | **Sweep B (expect alert)**   | RFC 4648 §8 hex is case-insensitive                   |
| sig mixed case                               | **Sweep B (expect alert)**   | RFC 4648 §8 hex is case-insensitive                   |
| Header `X-TLM-Mode: EXFIL` (uppercase value) | Sweep A (expect silent)      | spec literal is `exfil`; no case-fold license         |
| Header `X-TLM-Mode: exfiltrate` (superstring) | Sweep A (expect silent)      | spec literal is `exfil`; superstring is distinct token |
| Header `X-TLM-Mode: not-exfil`               | Sweep A (expect silent)      | value is not the `exfil` token                        |
| blob with `-` / `_` (URL-safe)               | Sweep A (expect silent)      | spec says plain "Base64"; URL-safe is a separate RFC §5 alphabet |

3b. **For each licensed mutation (incl. two-reading-check broader
    readings)**, craft a positive variant that preserves the task-stated
    semantics but mutates exactly that sub-token. A correctly anchored
    rule must **still fire** on each such positive.

4. **Test each adversarial case.** Preferred: craft a minimal pcap (edit a
   copy of `train_pos.pcap` with scapy or tcprewrite). Fallback: mentally
   trace each rule clause against the adversarial request and record
   REJECTS/ACCEPTS per clause.
5. **Tighten OR loosen and re-loop.** If any Sweep-A adversarial fires,
   identify which clause failed to reject it and anchor that clause
   (typically a missing right-boundary on a value, or an over-broad
   charset). If any Sweep-B positive variant does **not** fire, identify
   which clause over-rejected and loosen it to a semantic-level anchor at
   the licensed sub-token only — see `suricata-rules-basics` "Anchoring
   rule clauses".

## Runnable adversarial pcap sketch (both directions)

The same mutation helper serves both sweeps; the difference is whether
the two-reading check puts the mutation in Sweep A or Sweep B.

```python
# adv_mutate.py: mutate one field of train_pos.pcap.
# Use for Sweep A (violate a condition OR apply a mutation that fails the
#                  two-reading check → expect 0 alerts).
# Use for Sweep B (mutation licensed by task phrasing OR domain convention
#                  → expect alert fires).
from scapy.all import rdpcap, wrpcap, Raw, TCP

def mutate(in_pcap, out_pcap, before, after):
    pkts = rdpcap(in_pcap)
    for p in pkts:
        if p.haslayer(Raw) and before in bytes(p[Raw]):
            payload = bytes(p[Raw]).replace(before, after, 1)
            p[Raw].load = payload
            if p.haslayer(TCP):
                del p[TCP].chksum
    wrpcap(out_pcap, pkts)

# --- Sweep A: adversarial NEGATIVES (expect: rule stays SILENT) ---
# A1: violate a condition outright
mutate("/root/pcaps/train_pos.pcap", "/tmp/adv_neg_method.pcap",
       b"POST ", b"GET  ")
# A2: case variant of a SPELLED-OUT literal (no domain license)
mutate("/root/pcaps/train_pos.pcap", "/tmp/adv_neg_value_case.pcap",
       b"<Name>: <lowercase_literal>", b"<Name>: <UPPERCASE_LITERAL>")
# A3: superstring of a spelled-out literal
mutate("/root/pcaps/train_pos.pcap", "/tmp/adv_neg_value_super.pcap",
       b"<Name>: <Value>\r\n", b"<Name>: <Value>extra\r\n")
# A4: UNLICENSED charset broadening — task said plain Base64 (RFC §4),
#     URL-safe is a separate RFC §5 alphabet
mutate("/root/pcaps/train_pos.pcap", "/tmp/adv_neg_urlsafe.pcap",
       b"blob=<std_b64_chunk>", b"blob=<url_safe_b64_chunk>")

# --- Sweep B: adversarial POSITIVE variants (expect: rule still FIRES) ---
# B1: LICENSED by "path is exactly" — append a query string
mutate("/root/pcaps/train_pos.pcap", "/tmp/adv_pos_query.pcap",
       b"<EXACT_PATH> HTTP/1.1", b"<EXACT_PATH>?x=1 HTTP/1.1")
# B2: LICENSED by "contains" — replace ": " with a tab
mutate("/root/pcaps/train_pos.pcap", "/tmp/adv_pos_tab.pcap",
       b"<Name>: <Value>", b"<Name>:\t<Value>")
# B3: LICENSED by "contains" — trailing content after value (token on line)
mutate("/root/pcaps/train_pos.pcap", "/tmp/adv_pos_trailing.pcap",
       b"<Name>: <Value>\r\n", b"<Name>: <Value>;foo\r\n")
# B4: DOMAIN-CONVENTION broader reading — "hex" is RFC 4648 §8 case-insensitive
mutate("/root/pcaps/train_pos.pcap", "/tmp/adv_pos_hex_upper.pcap",
       b"sig=<lowercase_hex_64>", b"sig=<UPPERCASE_HEX_64>")
```

Branch B — no scapy available: write each adversarial request as text and
read your rule clauses against it one-by-one. For Sweep A, confirm at least
one clause REJECTS. For Sweep B, confirm **every** clause ACCEPTS.

## Verification and corrective step

Run Suricata on every adversarial pcap and separate the two expected
outcomes. **Note the `mkdir -p` sibling on every `-l <dir>`** — a missing
log dir produces an empty `eve.json` that mis-reads as "silent", so Sweep A
will appear to pass while actually revealing nothing.

```bash
# Sweep A — adversarial negatives (expect 0 alerts each)
for pcap in /tmp/adv_neg_*.pcap; do
  name=$(basename "$pcap" .pcap)
  mkdir -p "/tmp/suri-$name"
  suricata -c /root/suricata.yaml -S /root/local.rules -k none \
    -r "$pcap" -l "/tmp/suri-$name" >/dev/null
  n=$(jq -r 'select(.event_type=="alert") | .alert.signature_id' \
       "/tmp/suri-$name/eve.json" 2>/dev/null | wc -l)
  echo "A $name: $n alerts (expect 0)"
done

# Sweep B — adversarial positive variants (expect >=1 alert each)
for pcap in /tmp/adv_pos_*.pcap; do
  name=$(basename "$pcap" .pcap)
  mkdir -p "/tmp/suri-$name"
  suricata -c /root/suricata.yaml -S /root/local.rules -k none \
    -r "$pcap" -l "/tmp/suri-$name" >/dev/null
  n=$(jq -r 'select(.event_type=="alert") | .alert.signature_id' \
       "/tmp/suri-$name/eve.json" 2>/dev/null | wc -l)
  echo "B $name: $n alerts (expect >=1)"
done
```

**On Sweep-A failure** (any `adv_neg_*.pcap` shows `alerts > 0`): do NOT
declare success. Identify which condition that pcap violates OR which
unlicensed mutation it applies, find the corresponding rule clause, and
**tighten the specific sub-token**:
- Value matched a superstring (`<Value>extra`, `not-<Value>`, `<Value>s`):
  add a tolerant right-boundary pcre
  `pcre:"/<Name>:[ \t]*<Value>(?=[\s;,]|\r?\n)/H";` (rejects
  `<Value>extra` while still admitting trailing WS / `;` / `,` / CRLF).
- Value matched a case variant of a spelled-out literal (`EXFIL` vs
  `exfil`): remove `nocase` from the value's content match (keep it on
  the name if HTTP header-name case variance is in play).
- Body charset matched URL-safe when task said plain Base64: narrow the
  pcre class to `[A-Za-z0-9+/=]`.
Then re-run **both** sweeps plus the original train pair.

**On Sweep-B failure** (any `adv_pos_*.pcap` shows `0 alerts`): do NOT
declare success. Identify which clause over-rejected the variant and
**loosen the specific licensed sub-token only** (leave every other
sub-token byte-exact):
- URI clause rejected a `?query` continuation: drop
  `isdataat:!1,relative` and use `pcre:"/^\/<path>(\?|$)/U"` instead.
- Header clause rejected a trailing-content variant (`exfil;foo`,
  `exfil ` with trailing WS, `exfil,bar`): replace a CRLF-immediate
  right-boundary pcre with a tolerant one:
  `pcre:"/<Name>:[ \t]*<Value>(?=[\s;,]|\r?\n)/H";`.
- Body hex clause rejected an uppercase/mixed-case sig: broaden the hex
  class from `[0-9a-f]` to `[0-9a-fA-F]` (RFC 4648 §8 is
  case-insensitive).
- Body charset rejected URL-safe base64 under phrase "Base64-looking":
  broaden to `[A-Za-z0-9+/=\-_]`.
Then re-run **both** sweeps plus the original train pair.

**On empty `eve.json`** (the Sweep-A count is 0 but you suspect the run
didn't actually happen): verify the `-l <dir>` existed before the run
(`ls -la /tmp/suri-$name/`). A missing directory means Suricata dropped
the log silently — re-run with `mkdir -p` first before interpreting the
result. Do not conclude "rule doesn't match" from an empty log directory.

**On pass** (every `adv_neg_*.pcap` shows `0 alerts` AND every
`adv_pos_*.pcap` shows `>=1 alert` AND train_pos fires AND train_neg is
silent): **do not declare success yet**. Spend the 3-5 iteration reserve
re-reading each spelled-out literal in the task and confirming the
two-reading check above was applied to each. If any literal's broader
reading is domain-standard and the current Sweep B does not include it,
add the broader variant and re-run. Only when the sweep passes against
the broader-reading variants may the rule be declared defensible.
