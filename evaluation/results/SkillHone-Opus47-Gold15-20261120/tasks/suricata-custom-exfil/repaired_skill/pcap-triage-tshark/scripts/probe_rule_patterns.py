#!/usr/bin/env python3
"""Check candidate Suricata PCRE patterns against edge cases before loading them.

Two training captures are a smoke test, not proof that a pattern is exact. This
script re-checks the *logic* of a pattern on boundary inputs (off-by-one lengths,
wrong case, similar paths, prefix/suffix collisions). It does not run Suricata
and does not know your task: pass the patterns and probes you care about.

Usage:
  python3 probe_rule_patterns.py --selftest
  python3 probe_rule_patterns.py --pattern '(?<![0-9A-Za-z])key=[0-9a-fA-F]{64}(?![0-9A-Za-z])' \
      --match 'key='+64hex --no-match 'key='+65hex ...

Notes:
  * Python's `re` is close enough to libpcre2 for `[]{}()?!|` constructs; anchors
    and escapes are the same. It does NOT support Suricata modifiers such as
    startswith/isdataat/bsize -- model those separately (see --prefix/--suffix
    below). `\\A`/`\\Z` behave as PCRE's.
  * Run --selftest first to confirm the module works in this environment.
"""
import argparse
import re
import sys


def check(pattern, positives, negatives, flags=0):
    try:
        rx = re.compile(pattern, flags)
    except re.error as exc:
        return False, f"pattern does not compile: {exc}"

    problems = []
    for s in positives:
        if not rx.search(s):
            problems.append(f"  should match but did not: {s!r}")
    for s in negatives:
        if rx.search(s):
            problems.append(f"  should NOT match but did: {s!r}")
    return not problems, "\n".join(problems)


def model_anchored(literal, prefix=False, whole=False):
    """Model Suricata modifiers: startswith (prefix) and isdataat:!1,relative (whole)."""
    def test(buf):
        if whole:
            return buf == literal
        if prefix:
            return buf.startswith(literal)
        return literal in buf
    return test


def selftest():
    cases = [
        # Exact-length hex: {64} alone is NOT exact.
        (r"(?<![0-9A-Za-z])key=[0-9a-fA-F]{64}(?![0-9A-Za-z])",
         ["key=" + "a" * 64, "x=1&key=" + "b" * 64 + "&y=2"],
         ["key=" + "a" * 65, "xkey=" + "a" * 64, "key=" + "a" * 64 + "z"],
         "64-hex exact-length guard"),
        (r"(?<![0-9A-Za-z])key=[0-9a-fA-F]{64}",
         ["key=" + "a" * 65],
         [],
         "unguarded {64} also matches 65 chars (documented trap)"),
        # Base64 length with optional padding. `{80,}={0,2}` is NOT equivalent to
        # ">=80 total chars": with no padding the greedy class eats everything and
        # `={0,2}` matches empty; with padding the class stops short, so a value with
        # 80 chars *including* padding fails. Model the run, then the length.
        (r"(?<![0-9A-Za-z+/])data=[A-Za-z0-9+/]+={0,2}",
         ["data=" + "A" * 80, "data=" + "A" * 79 + "=", "data=" + "A" * 78 + "=="],
         ["taptap"],
         "base64 run with optional padding (length checked separately)"),
        # The {80,}={0,2} trap, demonstrated: 78+2 padding is a legal >=80 value but fails.
        (r"(?<![0-9A-Za-z])data=[A-Za-z0-9+/]{80,}={0,2}",
         ["data=" + "A" * 80],
         ["data=" + "A" * 78 + "=="],
         "unguarded {80,}={0,2} rejects padded 80-char values (documented trap)"),
        # Alternative that does count total characters: pad-aware tail.
        (r"(?<![0-9A-Za-z+/])data=(?=[A-Za-z0-9+/=]{80})([A-Za-z0-9+/]+={0,2})",
         ["data=" + "A" * 80, "data=" + "A" * 78 + "==", "data=" + "A" * 79 + "="],
         ["data=" + "A" * 79, "data=" + "A" * 76 + "=="],
         "lookahead-counted base64 length"),
        # Path exactness modelled with startswith/isdataat.
        (None, ["/known/fixed/path"], ["/known/fixed/path/extra", "/api/known/fixed/path"],
         "startswith+isdataat:!1,relative on the URI buffer"),
        # Whole header value, case-insensitive, CRLF-tolerant.
        (r"(?im)^x-my-header[ \t]*:[ \t]*value[ \t\r]*$",
         ["x-my-header: value\r\n", "X-My-Header: value\r\n", "a: 1\r\nx-my-header:value\r\n"],
         ["x-my-header: value-longer\r\n", "x-my-header-2: value\r\n"],
         "whole header line with nocase-equivalent m/i flags"),
    ]
    failures = 0
    for pattern, pos, neg, name in cases:
        if pattern is None:
            test = model_anchored("/known/fixed/path", prefix=True, whole=True)
            ok = all(test(s) for s in pos) and not any(test(s) for s in neg)
            detail = ""
        else:
            ok, detail = check(pattern, pos, neg)
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
        if not ok:
            failures += 1
            print(detail)
    print(f"\n{len(cases) - failures}/{len(cases)} passed")
    return 0 if failures == 0 else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", action="store_true", help="run the built-in edge-case self-test")
    ap.add_argument("--pattern", help="PCRE to test (Suricata syntax, without /.../P delimiters)")
    ap.add_argument("--match", action="append", default=[], metavar="STR", help="expected to match")
    ap.add_argument("--no-match", action="append", default=[], metavar="STR", help="expected NOT to match")
    ap.add_argument("--ignore-case", action="store_true", help="compile like PCRE /i")
    ap.add_argument("--multiline", action="store_true", help="compile like PCRE /m")
    args = ap.parse_args()

    if args.selftest:
        return selftest()
    if not args.pattern:
        ap.error("pass --pattern or --selftest")

    flags = 0
    if args.ignore_case:
        flags |= re.IGNORECASE
    if args.multiline:
        flags |= re.MULTILINE
    ok, detail = check(args.pattern, args.match, args.no_match, flags)
    print(("PASS  " + args.pattern) if ok else ("FAIL  " + args.pattern + "\n" + detail))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
