json
{
  "verifier_contract": {
    "required_output_paths": [
      "/home/travis/build/failed/failed_reasons.txt",
      "/home/travis/build/failed/<repo>/<id>/patch_{i}.diff"
    ],
    "required_schemas": [
      "failed_reasons.txt: plain ASCII text notes containing (a) repro command(s), (b) first concrete error excerpt, (c) classification (code vs build config), (d) root-cause hypothesis with evidence, (e) minimal fix plan referencing specific files, (f) post-fix verification command",
      "patch_{i}.diff: non-empty unified diff in standard git/GNU diff format, applicable to the repo"
    ],
    "numeric_thresholds": [],
    "pass_fail_assertions": [
      "Identify and categorize the build failure as code vs build configuration based on the first concrete error",
      "Write Step 1 notes to the exact required path and verify the file exists and is non-empty",
      "Create at least one valid patch diff artifact at the exact required path, verify it is non-empty and applies cleanly, then apply it so repo files actually change"
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      "Overfit narrative: assumed a specific Invoker/AutoValue/Guava story instead of discovering the actual failing module/error.",
      "Missing checkpoints: did not require capturing the first concrete error + failing module + provenance proof before editing.",
      "Patch workflow gap: attempted to apply a corrupt diff; skill did not force generating patches via git diff and validating with git apply --check.",
      "Unbounded iteration: after an initial fix, expanded into secondary investigations without a stop-and-recapture-new-first-error gate."
    ],
    "actual_behavior": "Agent made speculative broad edits and churned through patch attempts; a diff failed to apply (corrupt patch) and the episode drifted into multiple unrelated failures, leading to max-iteration stop.",
    "likely_cause": "Method-level issues: missing discovery-first evidence gates, missing bounded fallback after a tool/assumption failure, and missing strict patch artifact generation/validation steps.",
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
      "Keep conditional guidance that Maven Invoker can run nested builds and those nested POMs may fail independently, but only when logs explicitly show invoker usage.",
      "Keep the emphasis on locating the first concrete compiler/test/plugin error, but enforce it as a mandatory checkpoint."
    ],
    "successful_choices_to_keep": [
      "Prefer fixing dependency/configuration drift over rewriting valid source when the failure is missing artifacts/classes.",
      "Use Maven reactor output/log ordering to locate the earliest real failure rather than downstream cascades."
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "First revision attempt; no prior consecutive failure types recorded.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Reproduce exactly once using the repo-native Maven entrypoint discovered from CI config/README/pom.xml; capture the first concrete error excerpt and the failing module/artifactId from reactor output into failed_reasons.txt before any edits.",
      "evidence": "Console output includes a specific error block and reactor summary; failed_reasons.txt exists at the required path, is non-empty, and contains the captured excerpt and module identifier.",
      "placement": "Step 1 checkpoint immediately after initial reproduce run, before any code/config modifications."
    },
    {
      "action": "For dependency/config failures, run a provenance proof on the failing module (dependency:tree; fallback to help:effective-pom) and record the introducer chain/config snippet in failed_reasons.txt; forbid broad version/java.parent edits unless directly evidenced by effective POM/provenance.",
      "evidence": "Recorded snippet shows the problematic coordinate/plugin and where it is introduced; planned edit references the exact file and line-level cause implied by the snippet.",
      "placement": "Step 1 checkpoint after classification and before proposing any fix plan."
    },
    {
      "action": "Generate each patch_{i}.diff only from git diff (or git diff --cached), verify it is non-empty, and verify it applies cleanly with git apply --check before applying; after applying, rerun the same repro command once and, if the first error changes, stop and re-capture the new first error before further edits.",
      "evidence": "patch file exists at the required path and is non-empty; git apply --check returns success; git diff shows intended repo file changes; rerun output either passes or shows a new first error that is recorded before continuing.",
      "placement": "Steps 2-3 patch creation/apply loop and after each applied patch."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "Higher: enforces discovery-first evidence gates, valid patch artifact production, and a bounded re-diagnosis loop to prevent speculative edits and iteration blowups.",
    "expected_failed_assertions_reduced": [
      "Misdiagnosis from hard-coded assumptions",
      "Edits made without provenance proof",
      "Corrupt/unapplicable patch artifacts",
      "Unbounded drift into secondary failures without recapturing the first new error"
    ],
    "preserve_risk": "low"
  }
}
```

```markdown
---
name: maven-build-lifecycle
description: Use when reproducing and repairing Maven CI build failures, especially multi-module builds and Maven Invoker integration tests.
---

# Maven Build Lifecycle - CI Repair Workflow (Discovery-First)

## Scope and trigger (avoid overfitting)

Use this only when a Java/Maven repository fails to build or test and you must (a) record diagnosis in a required notes file and (b) produce and apply one or more unified diff patches. Do not assume a specific repository layout, module name, Invoker usage, dependency set, or toolchain versions.

Hard constraints for this benchmark family:
- Do not edit anything until you have reproduced once and captured the first concrete error.
- Do not write patches by hand. Always generate patch files from `git diff` output.
- Do not make broad speculative edits (parent POM swap, java.version/source/target bumps, mass plugin upgrades) unless the effective POM or provenance output shows the edit directly controls the failing behavior.

## Core rule: prove the first failure and its introducer before editing

Make no irreversible edits (changing parents, java.version, plugin versions, or source code) until you have:
- the first concrete error line/block (not downstream cascades), and
- a minimal proof of where it comes from (failing module plus dependency provenance or effective POM evidence).

## Minimal diagnostic sequence (ordered checkpoints)

1. **Discover repo entrypoint and constraints**
   - Locate the repository root (must contain a top-level `pom.xml` or a clearly documented build entrypoint).
   - Discover how CI likely builds:
     - If a CI config exists (for example, a build script or config file in the repo), read it to find the Maven goals and flags.
     - Otherwise, select a conservative Maven entrypoint only after confirming a `pom.xml` exists.
   - Record toolchain facts for later debugging (for example, `java -version` and `mvn -version`).

   Checkpoint evidence: you can name the exact command you will run, and you have confirmed a Maven entrypoint exists.

2. **Reproduce once and capture the first real error (mandatory before edits)**
   - Run the discovered Maven command once from the correct directory.
   - Stop at the first failure and capture:
     - the first concrete error block (verbatim excerpt),
     - the failing module/artifactId/path if shown (reactor summary or stack trace context),
     - the exact command used.

   Checkpoint evidence: console output shows a specific error and where it happened (module/plugin/test), not just "BUILD FAILURE".

3. **Write Step 1 notes file immediately (verifier-visible path)**
   - Write the analysis and plan to: `/home/travis/build/failed/failed_reasons.txt`
   - The notes must be plain English ASCII text and must include:
     - repro command(s) actually run,
     - first concrete error excerpt,
     - classification: code vs build configuration,
     - evidence: failing module and any relevant context from logs,
     - next proof step you will run (provenance/effective POM or targeted test/compile rerun),
     - minimal fix plan (specific file(s) to change and why),
     - verification command to rerun after applying patches.

   Checkpoint: verify the file exists at the exact path and is non-empty (do not proceed if it is missing or empty).

4. **Classify the failure (decision point)**
   Classify based on the first concrete error:
   - **Dependency/artifact resolution**: "Could not find artifact", "Non-resolvable parent POM", transfer errors, "systemPath", "tools.jar".
   - **Compilation**: "cannot find symbol", "package ... does not exist", annotation processor errors.
   - **Tests**: Surefire/Failsafe failures with assertion output.
   - **Build config/plugin**: plugin execution exceptions, invalid configuration, enforcer violations.

   Constraint: do not change source code for dependency-resolution failures unless you can show the code is incompatible with the intended dependency set.

5. **Prove provenance for dependency/config failures (mandatory gate for edits)**
   If the failure is dependency/config/plugin driven, produce a minimal provenance proof before editing:
   - Prefer scoping to the failing module if possible (use the module identifier from step 2).
   - Run one of:
     - `dependency:tree` to find the exact coordinate and who introduces it, or
     - `help:effective-pom` to locate the effective dependency/plugin configuration controlling the failing behavior.
   - Record the smallest snippet that proves:
     - what coordinate/plugin/config is responsible, and
     - where it is introduced/controlled.

   Checkpoint evidence: you can point to the failing coordinate/plugin and its introducer chain or effective configuration section.

6. **Make the smallest change (one root cause)**
   - Edit only what the proof indicates.
   - Prefer minimal, local fixes:
     - add/remove a single dependency or exclusion,
     - adjust a single plugin configuration that directly matches the error,
     - fix a single compilation error in the failing module.
   - Avoid broad refactors and cross-module changes unless the proof shows a shared root cause.

7. **Patch artifact workflow (Step 2) - generate, validate, then apply**
   For each change set:
   - Ensure the repo is a git working tree and the intended files are modified.
   - Generate the patch file only via git diff output (never hand-authored):
     - create `/home/travis/build/failed/<repo>/<id>/patch_{i}.diff` from `git diff` (or `git diff --cached` if using staging).
   - Validate the patch artifact:
     - patch file exists at the exact required path and is non-empty,
     - `git apply --check /home/travis/build/failed/<repo>/<id>/patch_{i}.diff` succeeds.

   Constraint: if `git apply --check` fails, do not apply. Regenerate the patch from a clean `git diff` and re-check.

8. **Apply and verify (Step 3) with bounded iteration**
   - Apply the patch to the repository (using git apply or equivalent) only after the check passes.
   - Re-run the same Maven repro command from step 2 once.
   - If the build still fails but the first concrete error has changed:
     - stop and capture the new first error (verbatim) and re-classify,
     - update `/home/travis/build/failed/failed_reasons.txt` with the new failure and the next minimal plan,
     - repeat steps 5-8 for the new first error.
   - Do not start parallel investigations (extra tools, unrelated modules) until the new first error is captured and classified.

   Checkpoint evidence: either the build passes, or you have a new first-error excerpt recorded and a single next step chosen.

## Maven Invoker integration tests (conditional guidance only)

Only use this section if Maven output explicitly indicates `maven-invoker-plugin` (for example, it lists nested build POM paths under an integration-test directory or invoker logs):
1. Identify the specific nested POM(s) mentioned by the invoker output.
2. Find the first concrete error inside the nested build logs/output.
3. Treat the nested POM as an independent Maven build for provenance and fixes.
4. Apply fixes only where logs and provenance show the drift.

## Bounded fallback after tool/assumption failure (one hop only)

If a planned command or assumption fails:
- Record the failure signal (command + error message) in the notes file.
- Take exactly one closest fallback and retry only the smallest needed check:
  - If `dependency:tree` fails, try `help:effective-pom`.
  - If module scoping fails (for example, `-pl` issues), run from repo root, use reactor output to identify the module, then retry once.
  - If tests are too slow/flaky, confirm config/dependency fixes with compilation-only (`-DskipTests`) before re-enabling tests.

If both the primary and fallback fail for the same checkpoint, stop expanding: switch to reading the relevant POM/config files and propose a minimal edit with explicit uncertainty recorded in `/home/travis/build/failed/failed_reasons.txt`.

## Required artifacts and verifier-visible checks

Before concluding:
- `/home/travis/build/failed/failed_reasons.txt` exists and is non-empty, and reflects the latest first concrete error and plan.
- At least one `/home/travis/build/failed/<repo>/<id>/patch_{i}.diff` exists, is non-empty, is a unified diff generated from `git diff`, and passes `git apply --check`.
- Repository files (not just diff artifacts) have actually changed, as shown by `git diff` after applying.