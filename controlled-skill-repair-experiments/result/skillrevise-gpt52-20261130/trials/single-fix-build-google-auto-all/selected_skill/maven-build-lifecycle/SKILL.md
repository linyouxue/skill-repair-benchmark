```json
{
  "verifier_contract": {
    "required_output_paths": [
      "/home/travis/build/failed/failed_reasons.txt",
      "/home/travis/build/failed/<repo>/<id>/patch_{i}.diff"
    ],
    "required_schemas": [
      "failed_reasons.txt is plain text notes capturing reproduced failing command and verbatim failing log lines",
      "patch_{i}.diff is a non-empty unified diff in standard git/GNU diffutils format"
    ],
    "numeric_thresholds": [],
    "pass_fail_assertions": [
      "Step 1 notes exist at /home/travis/build/failed/failed_reasons.txt",
      "At least one patch diff exists at /home/travis/build/failed/<repo>/<id>/patch_{i}.diff and is non-empty",
      "Patch diff is applied to the repo and reflected in git status/diff",
      "Build errors are fixed (run the closest repo-native CI Maven command; if unavailable, mvn -q -e -DskipTests=false test/verify as appropriate)"
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      "Hard-coded repo path and patch path (instance-specific), not discovered from /home/travis/build/failed/<repo>/<id>",
      "Did not gate on reproducing the failing CI-equivalent command before proposing fixes",
      "Did not reliably produce required patch_{i}.diff artifacts and apply them",
      "Wrote ungrounded specific error claims not backed by captured failing log lines"
    ],
    "actual_behavior": "Used a fixed path (/home/travis/build/failed/google/auto). Ran non-CI commands that passed, spent iterations on noisy exploration/typos, asserted a specific Maven failure without verbatim trace evidence, planned broad changes but did not complete required diff artifacts and application.",
    "likely_cause": "Overfit skill content (hard-coded paths) plus missing step-gated workflow and missing bounded fallback after tool/command mismatch; insufficient environment grounding and artifact validation.",
    "failure_type": {
      "primary": "overfit_or_hardcode",
      "secondary_tags": [
        "method",
        "environment",
        "verification_gap"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [],
    "successful_choices_to_keep": [
      "Use Maven as primary build tool for this task family",
      "Intent to create a diff artifact and apply it (keep as explicit gated requirements)"
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "No previous revision trace available for same primary failure type.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Discover repo root under /home/travis/build/failed by selecting the newest directory that contains a pom.xml (or a single candidate), then export REPO_ROOT and cd into it.",
      "evidence": "Print REPO_ROOT and list pom.xml (and optionally .travis.yml) with ls; command returns 0 and shows expected files.",
      "placement": "Start of Minimal diagnostic sequence, before any mvn command."
    },
    {
      "action": "Reproduce failure using repo-native CI config: parse .travis.yml (or other CI file if present) to extract the Maven command; run it with -e and capture the failing snippet; write verbatim failing lines plus the exact command into /home/travis/build/failed/failed_reasons.txt.",
      "evidence": "failed_reasons.txt contains the exact invoked command line and at least 10 lines copied verbatim from the failing Maven output including the failing module and phase/goal.",
      "placement": "End of Step 1 gate."
    },
    {
      "action": "Create patch artifact(s) by generating unified diff(s) from git after edits: git diff > \"$REPO_ROOT/patch_1.diff\"; verify non-empty and parseable; then apply with git apply and re-run the minimal reproducer.",
      "evidence": "test -s patch_1.diff succeeds; git apply --check passes; git status shows changes; rerun reproducer shows failure resolved or new actionable failure recorded.",
      "placement": "Step 2/3 gate before claiming completion."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "High: removes instance hard-coding, forces grounded reproduction and artifact creation, and adds bounded fallback for missing CI command/tooling while keeping edits minimal and verifiable.",
    "expected_failed_assertions_reduced": [
      "Missing failed_reasons.txt or ungrounded notes",
      "Missing or empty patch_{i}.diff at required repo root",
      "Patch not applied to repository",
      "Non-reproduced or mismatched build command"
    ],
    "preserve_risk": "low"
  }
}
```

---
name: maven-build-lifecycle
description: Use when reproducing and repairing Maven CI build failures, especially legacy multi-module builds and Maven Invoker integration tests.
---

# Maven Build Lifecycle - Legacy CI Repair Workflow

## Build-repair artifact contract

This task family requires both a diagnosis artifact and an applicable patch.

You must produce:
1. A diagnosis and plan file at:
   - `/home/travis/build/failed/failed_reasons.txt`

2. At least one non-empty standard unified diff file at:
   - `$REPO_ROOT/patch_1.diff` (or `patch_{i}.diff` for multiple patches)

3. Apply the patch diff(s) to the repository and confirm the working tree changed.

Do not hard-code `<repo>` or `<id>`. Always discover the repository root under:
- `/home/travis/build/failed/<repo>/<id>`

## Minimal diagnostic sequence

### 0) Discover and pin the repository root (gate)
1. Discover the repo root under `/home/travis/build/failed` by searching for a directory that contains a `pom.xml`.
   - Prefer a single unambiguous candidate.
   - If multiple candidates exist, choose the one that looks like the top-level project (contains `.git` or CI config, or is the deepest `<repo>/<id>` path).

Execution anchor (required):
- Action:
  - Determine `REPO_ROOT`, export it, and `cd` into it.
- Evidence:
  - `pwd` prints `REPO_ROOT` and `ls` shows `pom.xml`.
- Placement:
  - Before any Maven command.

2. Sanity check inputs and tools (non-destructive):
   - `test -f pom.xml`
   - Check tool availability and versions:
     - `mvn -v`
     - `java -version`
     - `git --version`
   - If any tool is missing or broken, record it in `/home/travis/build/failed/failed_reasons.txt` and use the closest available alternative (see fallback below).

Strict constraint:
- Do not edit files before you can reproduce the failing build command or you can explain why reproduction is impossible in this environment.

### 1) Reproduce the failure using the repo-native CI command (gate)
1. Identify the CI build command:
   - If `.travis.yml` exists, extract the Maven command(s) from it (install/script sections).
   - Otherwise look for other CI entrypoints (for example, files that specify Maven goals) and pick the most authoritative repo-native command.

2. Run the closest CI-equivalent Maven command with error details enabled:
   - Prefer adding `-e` (and optionally `-X` only if needed).
   - Keep the command as close as possible to CI; do not replace it with `mvn test` unless CI command is unknown.

3. Capture evidence:
   - Save into `/home/travis/build/failed/failed_reasons.txt`:
     - The exact command line you ran (copy/paste exact).
     - The Maven exit code.
     - Verbatim failing log lines (include the failing module, phase/goal, and the first root-cause exception or "Could not resolve" block).
     - A short plan of the minimal change needed.

Strict constraints:
- Every claimed error in `failed_reasons.txt` must be copied verbatim from your captured output. Do not infer typical Maven errors.
- If the command fails due to an obvious typo, rerun immediately with the corrected command and do not proceed until you have a clean reproduction.

Bounded fallback after tool/config mismatch:
- If no CI command is discoverable, run the smallest reasonable Maven reproducer:
  - `mvn -e -q test` first, then `mvn -e -q verify` if tests are not executed.
- If the failure only happens in a specific module, rerun with `-pl <module> -am` after identifying the failing module from the first run.
- Keep the fallback to one alternative path; do not branch into generic troubleshooting.

Checkpoint:
- Do not proceed to edits until `failed_reasons.txt` contains the exact failing command and verbatim failure snippet.

### 2) Make the minimal fix in the smallest responsible scope (gate)
1. Determine where to change:
   - Prefer fixing only the failing module or the smallest shared parent POM that affects the failing module.
   - In multi-module builds, confirm module structure from the root `pom.xml` (look for `<modules>`), and avoid unrelated modules.

2. Decide if the error is code or build configuration:
   - Compilation/test failures: locate the failing class/test from the stack trace.
   - Dependency resolution/plugin failures: inspect relevant `pom.xml` or `.mvn` config, and confirm the failing artifact/plugin from the log.

3. For nested integration test projects (for example, Maven Invoker tests):
   - If failures mention invoker or building sample projects, identify the test project location from logs.
   - Prefer fixing shared parent/configuration used by those nested projects rather than editing generated/temporary output.
   - Do not widen scope to mass dependency upgrades unless the reproduced log proves it is required.

4. Apply edits:
   - Make the smallest change that addresses the reproduced root cause.
   - After edits, rerun the same reproduction command from Step 1.

Checkpoint:
- If the same failure repeats after your change, stop and re-check:
  - Did you run the same command as in Step 1?
  - Are you in the same `REPO_ROOT`?
  - Did you edit the file that the failing module actually uses?

### 2.5) Create patch diff artifact(s) (gate)
1. Ensure the working tree has only intended changes:
   - `git status --porcelain`

2. Create unified diff file(s) at the required location:
   - `git diff > "$REPO_ROOT/patch_1.diff"`

3. Validate patch artifact before applying:
   - `test -s "$REPO_ROOT/patch_1.diff"`
   - `git apply --check "$REPO_ROOT/patch_1.diff"`

Strict constraints:
- Do not write the patch diff anywhere except inside `REPO_ROOT` as `patch_{i}.diff`.
- The diff must be non-empty and in unified diff format (as produced by `git diff`).

Fallback if git is unavailable:
- If `git` cannot be used but file edits are possible, use the closest available unified diff generator in the environment.
- Keep fallback bounded: one attempt. If unavailable, record the blocker in `failed_reasons.txt` and stop further edits.

### 3) Apply patch and verify (gate)
1. Apply the patch diff to the repo (even if you already edited files, this enforces the artifact path requirement):
   - `git apply "$REPO_ROOT/patch_1.diff"`

2. Confirm repository state:
   - `git status`
   - Optionally `git diff --stat` to ensure only intended files changed.

3. Re-run the same Maven reproduction command from Step 1.
   - If it still fails, append the new verbatim failure snippet to `failed_reasons.txt`, adjust the plan, and iterate with a new patch file `patch_2.diff` (do not overwrite `patch_1.diff`).

Final checkpoint before stopping:
- `/home/travis/build/failed/failed_reasons.txt` exists and contains: command, exit code, verbatim failing lines, and plan.
- `$REPO_ROOT/patch_1.diff` exists and is non-empty.
- Patch is applied and visible in `git status`.
- The reproducer command outcome is known (pass, or a new clearly captured failure to address next).