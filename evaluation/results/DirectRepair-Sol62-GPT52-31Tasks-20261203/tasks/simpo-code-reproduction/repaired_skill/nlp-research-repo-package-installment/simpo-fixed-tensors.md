# SimPO fixed-tensor loss reproduction

Use this checklist for the supplied SimPO checkout with `unit_test/unit_test_1.py`. For other revisions, check their test, manifests, and config rather than assuming these pins or paths still apply.

## Run the supplied code with the intended dependencies

- `environment.yml` pins Python 3.10.14 and PyTorch 2.2.2; the README also calls for Python 3.10 and PyTorch 2.2.2. Check `python3.10 -VV` before trying to install another interpreter. The test can run on CPU: it reads two saved log-probability tensors and calls `simpo_loss`. In this task checkout the trainer initialization for model loading is commented out. Do not fetch tiny-GPT2, train a model, or install Flash Attention, DeepSpeed, or the CUDA stack for this fixture run.
- On a CPU Linux host using a Python 3.10 venv, the following is a minimal installation plan for the public package indexes. The CPU wheel uses the same PyTorch release. The exported Hub pin (`0.22.2`) conflicts with Transformers 4.44.2 (`huggingface-hub>=0.23.2,<1.0`); choose a compatible version instead of silently discarding the core pins. TRL requires `rich` at import time in this checkout; include it explicitly.
  ```sh
  # PY points to the venv's absolute bin/python path.
  WHEELS=$(mktemp -d)
  "$PY" -m pip download --no-deps --dest "$WHEELS" \
      --index-url https://download.pytorch.org/whl/cpu 'torch==2.2.2+cpu' &&
  "$PY" -m pip install "$WHEELS"/torch-*.whl \
      'numpy==1.26.4' 'accelerate==0.29.2' 'datasets==2.18.0' \
      'transformers==4.44.2' 'trl==0.9.6' 'huggingface-hub==0.24.7' \
      'pyarrow==15.0.2' 'pandas==2.2.2' 'rich==13.7.1'
  ```
  Use an existing matching wheelhouse instead if offline. If only the CPU index is unavailable, the same `torch==2.2.2` release may be available from PyPI; check disk space first because the Linux PyPI build can pull CUDA libraries even for a CPU run. With more of the exported pins present, check compatibility before adding them. `rich==13.7.1` is a known working import dependency for this repo/TRL pair; the export uses an older version. A useful smoke test from the repo root is `"$PY" -c 'from scripts.simpo_trainer import SimPOTrainer; from scripts.simpo_config import SimPOConfig; SimPOConfig(output_dir="./simpo_output")'`.
- Read §2.2–2.3 (Eqs. 4–6) of the supplied paper. Use `pdftotext -f 3 -l 4 -layout paper.pdf -` if available or extract those pages with a PDF library. If neither is installed, the supplied `paper.json` is extracted text keyed by page number (`"3"` and `"4"`); use it to locate the equations without installing a PDF tool. The code's `concatenated_forward` passes already-averaged response token log probabilities, and `get_batch_loss_metrics` takes the mean *after* calling `simpo_loss`. Preserve one result per chosen/rejected pair.
- For the default sigmoid case, Eq. (6) is `-logsigmoid(z)` where `z = beta * (chosen_avg_logp - rejected_avg_logp - gamma_beta_ratio)`. The config stores `gamma / beta`, not `gamma`. Use `torch.nn.functional.logsigmoid` for stability. Honor the configured sigmoid label smoothing (weights `1-s` and `s` for `z` and `-z`) and the optional hinge loss `relu(1 - z)`. Return `beta * logp` for each metric reward, detached from autograd; keep the losses differentiable. Operate on the existing tensor device, not on `self.accelerator`, which the test's trainer initialization doesn't create.
## Generate fresh deliverables

Record a checksum from the repo root **before editing the trainer**:

```sh
cd /root/SimPO && sha256sum unit_test/unit_test_1.py > /tmp/simpo-test.sha256
```

After the edit and the import smoke test, move any existing `/root/loss.npz` aside so it cannot be mistaken for new output. Run the test in module mode so `scripts` is importable and the relative `unit_test/tensors` paths resolve. Use the same environment for both log commands and the test:

```sh
cd /root/SimPO &&
"$PY" -VV > /root/python_info.txt 2>&1 &&
"$PY" -m pip freeze >> /root/python_info.txt &&
"$PY" -m unit_test.unit_test_1 &&
sha256sum -c /tmp/simpo-test.sha256 &&
test -s /root/loss.npz && test -s /root/python_info.txt
```

Do not edit the test or change its fixture paths. Let the test write `/root/loss.npz` itself.

## Independent check of the default fixture output

Run this from the repo root **after** the unchanged test has produced a fresh archive. Read the config defaults used by the test without importing the loss implementation. The NumPy softplus form below is an independent reference, not an alternate artifact writer.

```sh
"$PY" - <<'PY'
from pathlib import Path

import numpy as np
import torch
from scripts.simpo_config import SimPOConfig

args = SimPOConfig(output_dir="./simpo_output")
assert args.loss_type == "sigmoid" and args.label_smoothing == 0
fixtures = Path("unit_test/tensors")
chosen, rejected = (
    torch.load(fixtures / f"policy_{name}_logps.pt", map_location="cpu", weights_only=True).numpy()
    for name in ("chosen", "rejected")
)
assert chosen.shape == rejected.shape and chosen.dtype == rejected.dtype
z = args.beta * (chosen.astype(np.float64) - rejected.astype(np.float64)) - args.beta * args.gamma_beta_ratio
reference = np.logaddexp(0.0, -z)
with np.load("/root/loss.npz", allow_pickle=False) as result:
    assert result.files == ["losses"], result.files
    losses = result["losses"]
assert losses.shape == chosen.shape, (losses.shape, chosen.shape)
assert losses.dtype == chosen.dtype, (losses.dtype, chosen.dtype)
assert np.isfinite(losses).all()
np.testing.assert_allclose(losses, reference, rtol=1e-6, atol=1e-7)
print(f"Verified all {losses.size} losses: shape={losses.shape}, dtype={losses.dtype}, "
      f"max absolute error={np.max(np.abs(losses - reference)):.3g}")
PY
```

The supplied test's `OK` means it exported the results; it does not compare them to expected values. An independent comparison is stronger local evidence, but it is not proof that an external evaluator saw the files or accepted them.
