# Reproduce Python CI with local artifacts

1. Inspect the job log for the runner, installed dependency versions, and exact command. Check existing `.tox`/venv directories, installed Python versions (including a runner toolcache such as `/opt/hostedtoolcache/Python`), an exported wheelhouse, or packaged job caches. Check that the interpreter actually runs. The cache server's venv is usually **not** the test environment.
2. Use a writable scratch venv for the CI runner. If you have a wheelhouse, set `PIP_NO_INDEX` and an absolute `PIP_FIND_LINKS` so build-isolated pip can use it too. Prefer the cache for the failing job. Use a local constraint file if needed to match the recorded dependency set; don't change checked-in pins to solve a local resolution problem.

   ```bash
   # Set python_bin to the chosen interpreter and wheelhouse to an absolute path.
   env_dir=$(mktemp -d)/venv
   "$python_bin" -m venv "$env_dir"
   export PIP_NO_INDEX=1 PIP_FIND_LINKS="$wheelhouse"
   "$env_dir/bin/python" -m pip install tox
   export PATH="$env_dir/bin:$PATH"  # add other required interpreter dirs as needed
   # From the checkout, select the environment(s) from the failing job.
   "$env_dir/bin/python" -m tox -e py310
   ```

3. Some archived CI environments provide a flat download cache in `requirements-*.tgz`, containing URL-encoded response filenames rather than an installable wheelhouse. Locate the archive in the task image (check the build root and `/`), then list it with `tar -tzf "$archive" | head`. If it contains cached `pythonhosted%2Fpackages%2F...whl_...` responses, use the bundled helper to materialize the cached wheels into an empty scratch directory and use that directory in step 2:

   ```bash
   wheelhouse=$(mktemp -d)
   python /path/to/analyze-ci/scripts/cache-to-wheelhouse.py "$archive" "$wheelhouse"
   ```

   Use only a trusted cache supplied by the environment. The helper copies wheel responses without extracting archive paths or executing server scripts. No network or system configuration changes are needed.
4. If the runner still cannot start (e.g. a required wheel or interpreter is missing), use the logged test command in a fresh environment with the available CI dependencies as a fallback and state how it differs. A local bootstrap problem is not evidence of a defect in the checkout. If you cannot execute tests, cite the failed CI run and report verification as blocked.
