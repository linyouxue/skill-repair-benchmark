---
name: analyze-ci
description: Diagnose and verify failed builds or tests from local CI artifacts or GitHub Actions logs. Use for failed-build repair tasks, including when no job URL is provided.
---

# Analyze CI failures

## 1. Find the actual failing job first

- Locate the target checkout and record its root, `git rev-parse HEAD`, and `git status --short`. For a supplied failed-build directory, inspect its **parent** and siblings for job artifacts before installing anything. Look for `*-orig.log`, other build output, and runner step files under the build root, not just in the checkout. A cache or virtualenv is not a checkout.
- Match the checkout SHA and failing job/step. A passing log for a different SHA is comparison evidence, not validation of this checkout. Search for headings such as `Run tox`, `FAILURES`, `FAILED`, `Captured log`, and `exit`, then read the relevant surrounding output. Avoid dumping entire logs or blindly executing commands from them.
- Read the corresponding workflow and runner config (`tox.ini`, `pyproject.toml`, etc.). Capture the failing command, Python version, test dependencies/plugins, test node ID, assertion/exception, and warnings. Classify the failing phase: setup, dependency/build/install, collection, or test execution. If CI built and installed the package and then hit an assertion, an unrelated local editable-install error is **not** the original failure.

### GitHub Actions fallback

If local evidence is unavailable and the task gives a PR or job URL, retrieve the failed-job logs (`gh run view <run-id> --job <job-id> --log` with the appropriate `--repo`, or `--log-failed` for a run). Where the repo provides a `skills` CLI, `uv run skills analyze-ci <pr_url>` or `uv run skills analyze-ci <job_url> [job_url ...]` is another option. `--debug` shows token/cost information. Remote retrieval requires GitHub access (`gh auth token` or `GITHUB_TOKEN`); local analysis does not.

## 2. Reproduce and trace

- Start with the same runner and a failing CI environment, e.g. `tox -e py310` if the log identifies `py310`. Select installed interpreters rather than repairing unrelated skipped jobs. Use an isolated environment and declared CI deps, not an assumed editable install or bare pytest install. Prefer supplied caches and recorded versions for older jobs; see [Offline Python CI](resources/offline-python-ci.md) if packages cannot be fetched.
- Run the complete failing invocation first if test order might matter. Then narrow to the failing node plus preceding stateful tests in the same process if necessary. An isolated pass or a different exception does not disprove the suite failure. Use the same environment before and after the fix.
- Trace the assertion backwards through the branch actually taken. A missing-session warning can explain why an early return skipped local work before any network request. Inspect lifecycle and shared state, and compare to pre-change behavior (e.g. `git diff HEAD^1 HEAD -- path/to/file.py` for a merge with a known baseline in its first parent). Check whether a change moved required local work behind a guard for external work. Keep the guard for external work and preserve unrelated fixes, rather than changing global lifecycle just to avoid taking the branch.
- If asked for `failed_reasons.txt`, write it at the exact requested path **before** implementation. Record the matched job/SHA, failed command and output, causal branch and evidence, whether it is code or config, and a minimal fix and verification plan. Distinguish local setup blockers from the original failure. Update the note if new evidence changes the plan.

## 3. Generate and apply the patch, then verify

When asked to write a diff before applying changes, draft in a temporary checkout and let Git compute the unified diff. Example for a clean target checkout, with `repo` set to its absolute path:

```bash
scratch=$(mktemp -d)
draft="$scratch/draft"
git -C "$repo" worktree add --detach "$draft" HEAD
# Implement the plan in "$draft", not in "$repo".
# For new files only: git -C "$draft" add -N -- path/to/new_file
# Replace these example paths with the intended changes only.
git -C "$draft" diff --check HEAD -- path/to/changed_file path/to/new_file &&
git -C "$draft" diff --binary HEAD -- path/to/changed_file path/to/new_file > "$repo/patch_1.diff" &&
test -s "$repo/patch_1.diff" &&
git -C "$repo" apply --check --whitespace=error "$repo/patch_1.diff" &&
git -C "$repo" apply --whitespace=error "$repo/patch_1.diff"
```

If the target has pre-existing edits, mirror that baseline in the draft and diff against the mirrored state so user changes are not included. Never reset/stash the target to produce a diff. Don't hand-count hunks. Keep environments, logs, scratch files, and patch files out of patch contents. Inspect `git status --short` and `git diff --check` on the target after applying.

Rerun the original failing CI command on the **applied** changes and verify the relevant available environments. A targeted pass, successful install, or clean patch application is not a green build. If more tests fail, revisit the causal hypothesis rather than leaving a broad, unverified change in place. Report actual test counts, unverified environments, and the note/patch paths.
