```json
{
  "verifier_contract": {
    "required_output_paths": [
      "/home/travis/build/failed/failed_reasons.txt",
      "/home/travis/build/failed/<repo>/<id>/patch_{i}.diff"
    ],
    "required_schemas": [
      "failed_reasons.txt: plain text notes containing (a) repro command(s), (b) first concrete error, (c) root cause hypothesis with evidence, (d) minimal fix plan",
      "patch_{i}.diff: non-empty unified diff in standard git/GNU diff format applicable to the repo"
    ],
    "numeric_thresholds": [],
    "pass_fail_assertions": [
      "Build errors are identified and categorized as code vs build configuration",
      "At least one patch diff is written, then applied to the repository",
      "Final state is consistent: intended repo files changed (not only diff artifacts)"
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      "Skill grounded the workflow in a repository-specific Invoker/AutoValue/Guava narrative instead of discovering the actual failing module and error.",
      "Skill lacked mandatory checkpoints to prove which dependency introduced the failure before editing build files.",
      "Skill encouraged broad, speculative edits (parents/java.version/source) without evidence, causing iteration blowup."
    ],
    "actual_behavior": "Agent followed an over-specific skill, misattributed a JDK11 tools.jar failure, made wide-ranging changes across build config and source, and exceeded iteration limits.",
    "likely_cause": "Over-specific hard-coded paths/versions and missing discovery-and-proof checkpoints led to false certainty and context pollution; no bounded fallback when the assumed failure mode (Invoker POM drift) was absent.",
    "failure_type": {
      "primary": "method",
      "secondary_tags": [
        "overfit_or_hardcode",
        "verification_gap",
        "environment_mismatch",
        "context_pollution"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "Noted that Maven Invoker can run nested builds and that nested POMs may fail independently (keep as conditional guidance only).",
      "Emphasis on finding the first concrete compiler/test error (keep, but enforce as a checkpoint)."
    ],
    "successful_choices_to_keep": [
      "Prefer fixing dependency/configuration drift over rewriting valid source when the issue is missing artifacts/classes.",
      "Use build logs/reactor output to locate the earliest real failure."
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "No previous revision trace; first repair attempt.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Reproduce once with the repo-native build entrypoint (discover via pom.xml/README/CI config), capture the exact failing Maven goal/module, then run dependency provenance proof: mvn -pl <failing-module> -DskipTests dependency:tree (or help:effective-pom) to identify the introducing dependency for the first error before editing.",
      "evidence": "Console shows the first failing error line, the failing module/artifactId, and a dependency:tree/effective-pom snippet that contains the problematic coordinate and its introducer path.",
      "placement": "Procedure: Analyze -> Validate -> Act decision point before any edits."
    },
    {
      "action": "Final artifact check: write /home/travis/build/failed/failed_reasons.txt and confirm readability; write at least one non-empty /home/travis/build/failed/<repo>/<id>/patch_1.diff and verify it applies cleanly with git apply --check before applying.",
      "evidence": "test -s failed_reasons.txt succeeds; patch diff exists and is non-empty; git apply --check exits 0; git diff shows intended repo file changes.",
      "placement": "Before finishing Step 1 notes; before and after applying patches in Steps 2-3."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "Higher: replaces hard-coded repo narrative with a discovery-first, proof-driven workflow; reduces speculative edits and iteration blowups; adds bounded fallback when tools/commands differ.",
    "expected_failed_assertions_reduced": [
      "Misdiagnosis due to over-specific assumptions",
      "Edits made without evidence of dependency provenance",
      "Artifacts written to wrong path or not verified/applicable"
    ],
    "preserve_risk": "low"
  }
}
```

---
name: maven-build-lifecycle
description: Use when reproducing and repairing Maven CI build failures, especially multi-module builds and Maven Invoker integration tests.
---

# Maven Build Lifecycle - CI Repair Workflow (Discovery-First)

## Scope and trigger (avoid overfitting)

Use this only when a Java/Maven repository fails to build or test and you must (a) record diagnosis in a required notes file and (b) produce/apply one or more unified diff patches. Do not assume a specific repository layout, module name, Invoker usage, or dependency versions.

## Core rule: prove the first failure and its introducer before editing

Make no irreversible edits (changing parents, java.version, plugin versions, or source code) until you have:
- the first concrete error line (compiler/test/artifact resolution), and
- a minimal proof of where it comes from (module + dependency provenance or effective POM).

## Minimal diagnostic sequence (ordered checkpoints)

1. **Discover repo entrypoint and constraints**
   - Confirm you are inside the target repository root (it must contain a top-level `pom.xml` or a clear build entrypoint).
   - Discover how CI likely builds:
     - If a CI config exists, read it to find the Maven goals and flags.
     - Otherwise, prefer a conservative default: `mvn -B -U -e -DskipTests=false test` (or `verify`) only after confirming a `pom.xml` exists.
   - Check Java and Maven versions available (`java -version`, `mvn -version`) and record them in notes.

2. **Reproduce once and capture the first real error**
   - Run the discovered/closest Maven command from (1) and stop at the first failure.
   - Record, verbatim, the first concrete error block (not downstream cascades), plus the failing module/artifactId if shown by the reactor summary.

   Checkpoint evidence: Maven output contains a specific error (missing artifact, compilation failure, test assertion, plugin execution failure) and identifies where it happened.

3. **Classify the failure (decision point)**
   - **Dependency/artifact resolution**: messages like "Could not find artifact", "Non-resolvable parent POM", "Could not transfer artifact", "systemPath", "tools.jar".
   - **Compilation**: "cannot find symbol", "package ... does not exist", annotation processor errors.
   - **Tests**: Surefire/Failsafe failures with assertion output.
   - **Build config/plugin**: plugin execution exceptions, invalid configuration, enforcer rules.

   Constraint: Do not change source code for dependency-resolution failures unless you can show the source is incompatible with the intended dependency set.

4. **Prove provenance for dependency-driven failures (mandatory for edits)**
   - If the failure is missing artifacts/classes, identify the introducing dependency before editing:
     - Prefer `mvn -pl <failing-module> -DskipTests dependency:tree` to locate the exact coordinate and who brings it in.
     - If `dependency:tree` is unavailable or too slow, use `mvn -pl <failing-module> -DskipTests help:effective-pom` and search for the dependency/plugin configuration that matches the failing coordinate.
   - Save the minimal snippet (introducer path or effective POM fragment) into notes.

   Checkpoint evidence: You can point to (a) the failing coordinate and (b) its introducer chain or effective configuration.

5. **Environment compatibility branch (JDK 9+ tools.jar style failures)**
   - If errors mention `tools.jar`, `com.sun:tools`, `systemPath`, or a missing JDK-internal jar:
     - Prefer a minimal dependency/config fix: exclude the offending dependency where it is introduced, upgrade the introducing dependency to a JDK-9+-compatible version, or gate the dependency behind a JDK-specific profile that is off by default.
     - Do not "fix" by blindly bumping `java.version` or changing unrelated parents unless the effective POM shows those properties directly control the failing dependency selection.

   Checkpoint evidence: dependency:tree/effective-pom shows the exact dependency (or plugin) that references the removed jar and where to change it.

6. **Make the smallest change and validate locally**
   - Change one thing at a time.
   - Re-run the same Maven command used to reproduce the failure (or the smallest scoped equivalent, e.g., `-pl <module> -DskipTests=false test`) after each change.
   - If the failure changes, update notes with the new first error and repeat steps (3)-(6).

   Constraint: Avoid broad refactors. Do not modify multiple modules unless the provenance proof shows they share the same root cause.

## Maven Invoker integration tests (conditional guidance only)

If (and only if) the output explicitly indicates `maven-invoker-plugin` failures (for example, it lists nested build POM paths under an integration-test directory):
1. Locate the named nested POM(s).
2. Inspect the corresponding Invoker `build.log` (or CI output) to find the first concrete error inside the nested build.
3. Treat the nested POM as an independent Maven build: run provenance checks from that nested root if needed.
4. Repair dependency/configuration drift in that nested build only if proven by logs and provenance output.

## Required artifacts and verifier-visible checks

Before finishing any step, satisfy these file/path checks exactly (do not silently write elsewhere):

1. **Notes file (Step 1)**
   - Write diagnosis and plan to: `/home/travis/build/failed/failed_reasons.txt`
   - Include:
     - the exact repro command(s) you ran,
     - the first concrete error (verbatim excerpt),
     - classification (dependency/config vs code),
     - provenance proof (dependency introducer or effective config),
     - minimal fix plan (what file(s) to change and why).

   Checkpoint: ensure the file exists and is non-empty and readable at the exact path.

2. **Patch artifacts (Step 2)**
   - Write unified diff patch files to: `/home/travis/build/failed/<repo>/<id>/patch_{i}.diff`
   - Ensure each patch is non-empty and applies cleanly:
     - Run a dry-run apply check (for example, `git apply --check <patch>`), then apply.

   Checkpoint: patch file exists and is non-empty; apply check passes; `git diff` shows intended repo file changes.

## Bounded fallback after tool/assumption failure

If the planned command or plugin goal fails due to missing tools or unsupported environment:
- First, record the failure signal (command + error).
- Then choose one closest alternative and retry only the smallest check needed:
  - If `dependency:tree` fails, try `help:effective-pom`.
  - If module selection `-pl` fails, run from repo root and use reactor output to identify the module path, then retry.
  - If tests are too slow or flaky, run compilation-only (`-DskipTests`) to confirm dependency/config fixes before re-enabling tests.

Stop expanding fallbacks after one alternative per checkpoint; if both fail, revert to reading Maven output/config files and propose a minimal change with explicit uncertainty noted in the notes file.