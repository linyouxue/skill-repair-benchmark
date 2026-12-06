---
name: output-validation
description: "Check deliverables against the sample manifest and review actual mask content, not just file format."
---

# Required checks before claiming completion

Run the validator, not just a printout of the command. For the usual constant-rate task:

```bash
python3 /work/skills/output-validation/scripts/validate.py \
  /root/input.mp4 /root/pred_instructions.json /root/pred_dyn_masks.npz --fps 5
```

- Confirm both paths are correct. JSON interval keys are integers in `s->e` format and cover `[0, N)` exactly (no gaps, overlaps, zero-width intervals or extra frames). Lists are nonempty and contain only allowed labels. `Stay` is exclusive of other labels.
- Archive stores `shape = [height, width]` at source resolution and exactly three arrays for each sample ordinal. For all frames check 1-D binary unit data, integer column indices within range and strictly sorted per row, and integer row pointers of length `height+1`, starting at zero, nondecreasing and ending at `len(indices) == len(data)`. No extra frame keys. A reviewed empty mask has empty data/indices and an all-zero pointer array.
- For VFR or a separately specified manifest, validate against its actual `N` rather than the CFR calculation. Both output streams must correspond to exactly the same times and source frames.

# Semantic checks (no ground truth needed)

- Render **final binary mask overlays** on the original current frames (the mask exporter produces these). Review all samples for a short clip. Confirm that low-texture interiors of independently moving objects are included and previous positions, gaps between objects and stationary surfaces are not. When only residual stripes light up on building edges, fixed foreground or parked objects, the camera compensation is not sufficient; revisit the mask workflow.
- Look at frame 0 and the last frame on purpose. Check empty or nearly empty frames and sudden mask-area changes against nearby samples; comparisons missing on one side are not evidence of absence. Follow weak/small objects at a readable scale. Verify clipped moving objects are masked only where visible. Do not retune the motion labels merely to account for foreground mask errors.
- Format passing does **not** imply detection passing. Report only checks you ran and note if visual review was unavailable. Keep diagnostic intermediates outside the requested two output files.
