---
name: nlp-research-repo-package-installment
version: "1.1"
description: Set up a version-matched environment for NLP paper code, run the unchanged reproduction test, and independently validate the requested numerical artifacts.
---

# Reproduce an NLP research result

A command that exits successfully is not necessarily a numerical check. In particular, a test that only writes a file cannot tell you whether the loss in it is right. Establish the environment, run the original test, and validate what it produced.

For the SimPO `simpo_loss` task, read [the fixed-tensor reproduction checklist](simpo-fixed-tensors.md) before installing anything.

## 1. Inspect the task before installing

- Locate the repo, test, fixtures, paper, and requested output paths. Read the test to identify its imports, working-directory assumptions, and whether it asserts values or just exports them. Record a checksum of any test the user says not to edit.
- Use the project README and dependency manifests. Prefer `environment.yml` / `environment.yaml` as the base when present; use `requirements.txt`, `pyproject.toml`, and setup files for supplemental dependencies as directed by the README. Note the Python version, framework version, hardware, and optional extras. A pip subsection of a Conda export is not necessarily a solvable requirements file on another platform.
- Record the initial interpreter's `-VV`, `-m pip --version`, and `-m pip freeze` in a separate scratch log. Use `python3` or an absolute executable if `python` does not exist. Do not substitute this initial snapshot for the requested **final** environment log.

## 2. Choose an isolated, compatible environment

1. **Look for a matching interpreter first.** Check versioned commands such as `python3.10`, established project environments, and installed Conda/uv interpreters (`uv python find <version>` if available, or inspect `$UV_PYTHON_INSTALL_DIR` if set). Check `-VV`; the default interpreter may not be the only one present. Use the declared patch version if feasible, and prefer the declared major/minor over the latest Python.
2. **Use a writable environment.** For example, with an existing compatible Python:
   ```sh
   python3.10 -m venv "$HOME/.venvs/repro"
   PY="$HOME/.venvs/repro/bin/python"
   "$PY" -VV && "$PY" -m pip --version
   ```
   If the repo needs the full Conda stack and it is supported, create the named environment from its manifest rather than translating everything to pip.
3. **If no matching Python is installed**, use an available environment manager, e.g. `uv python install <version>` then `uv venv --python <version> --seed "$HOME/.venvs/repro"`. If bootstrapping uv on an externally managed system, do not install into system Python. A pip that supports `--python` can seed/use a writable bootstrap environment even if system Python lacks `ensurepip`:
   ```sh
   python3 -m venv --without-pip "$HOME/.venvs/repro-bootstrap" &&
   python3 -m pip --python "$HOME/.venvs/repro-bootstrap/bin/python" install 'uv==0.9.7'
   ```
   Run the installed uv by absolute path. If even the `venv` module is missing, use an existing manager or the official standalone installer where allowed. Permission failure under `/opt` is a reason to choose a user-writable location, not to abandon the version pin. If network access is unavailable, first check for provisioned environments or a local wheelhouse (`--no-index --find-links <wheelhouse>`).
4. **Install what the requested path uses.** Retain repo pins for the packages the test imports (including import-time dependencies of the module), and keep compatible transitive pins where practical. For a CPU tensor-only test, use the matching CPU build of PyTorch if the repo's version is available; do not pull unpinned PyTorch plus a large GPU stack, or build CUDA-only training dependencies just for this test. Use official package sources. If pins conflict, read the resolver's version constraints, keep the core versions, and make a targeted, recorded adjustment. Use `"$PY" -m pip` consistently. Check `pip check` and smoke-import the **actual module used by the test**, not just top-level libraries; lazy imports may expose missing extras. If you must use a fallback version, state exactly what changed.

## 3. Implement and run the actual test

- Read the relevant equations and trace the call site and config before coding: check how inputs are normalized, how hyperparameters are parameterized (e.g. a ratio vs. a raw margin), tensor shape/dtype/device, and where reduction belongs. The PDF skill can help extract the relevant pages. Make the smallest source edit that implements the contract; do not change the fixtures, test, or numerical settings to make the result pass.
- Use the same interpreter for imports, logging, the test, and verification. Run from the root expected by the test. In a Python repo whose test imports sibling packages and uses repo-relative fixture paths, use `cd <repo> && "$PY" -m package.test_module`. If direct script invocation is required, set `PYTHONPATH` to the repo root for that command. Do not edit test imports to fix the launch context.
- Write the user's environment log using the final environment after the last install. For a request like `/root/python_info.txt`, use `"$PY" -VV > /root/python_info.txt 2>&1 && "$PY" -m pip freeze >> /root/python_info.txt`. Verify both commands ran. If rerunning after a dependency change, refresh the log.

## 4. Check the deliverables before finishing

- Ensure the requested file was generated by **this** invocation (use a fresh target or move any pre-existing generated artifact aside before running). Reopen the exact output path. For NPZ files, use `np.load(path, allow_pickle=False)` and check the exact key spelling, expected shape and dtype, and that values are finite where expected.
- Compute an independent reference for the supplied fixtures directly from the paper using a stable expression in higher precision. Compare the **whole array**, not just selected values, and check at least one simple edge case (e.g. equal scores or a pair at the margin). Keep model scores, settings, and device fixed as requested; don't regenerate random fixtures or round values to match a printout. Use a tolerance appropriate to the dtype, or the evaluator's documented tolerance when known. If needed, run the original test a second time under the same environment to check repeatability.
- Verify the test checksum is unchanged and the environment log belongs to the run. Keep the generated artifact at the requested absolute path in the task environment, not just in stdout or a different workspace.
- If an external check reports only FAIL, do not infer its cause from that alone. Distinguish import/environment failure, missing or stale output, archive contract mismatch, numerical mismatch, and unknown evaluator issues with evidence. Report the actual test/validation status; if setup is blocked, say which dependency or command failed. Never substitute mock packages, a copied answer array, or a fabricated environment log for a real test run.
