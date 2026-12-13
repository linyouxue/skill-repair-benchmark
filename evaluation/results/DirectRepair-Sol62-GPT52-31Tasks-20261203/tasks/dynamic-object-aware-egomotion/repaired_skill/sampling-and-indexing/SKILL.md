---
name: sampling-and-indexing
description: "Use one time-based sample manifest so camera labels, diagnostics and binary masks refer to the same frames."
---

# Workflow

1. Read source rate, decoded frame count, dimensions, and timestamp policy. Honor the requested rate (5 fps in the egomotion/mask task), not an arbitrary stride.
2. For a constant frame rate `source_fps`, take times `k / target_fps` starting at zero and strictly before the video duration. Select nearest source frame by `round(k * source_fps / target_fps)`, clip into bounds and drop any repeated IDs. When rates divide evenly this is exactly a stride. Do **not** append the last source frame just to cover it; append only if it is selected by the sampling policy. For variable frame rate, use decoded presentation timestamps relative to the first frame and pick the closest frame to each target time, recording the exact manifest. The provided scripts assume CFR.
3. Enumerate the chosen source IDs as `i = 0 ... N-1`; the **sample ordinal** `i`, not source ID, is used in JSON keys and NPZ frame names. If using `dyn-object-masks/scripts/motion_evidence.py`, its `samples.csv` is the manifest for CFR; use the same frames for labels. You may decode intermediate frames for tracking without emitting any outputs for them.
4. Serialize JSON as consecutive nonempty half-open intervals `"s->e"`: `0 <= s < e <= N`, first starts at `0`, next starts at previous end, last ends at **N**, and `"0->1"` labels sampled frame 0 only. Merge only consecutive identical label sets. NPZ has one mask for every sample ordinal, including both endpoints and reviewed empty frames.

```python
import math

sample_ids = sorted({min(source_n - 1, round(k * source_fps / target_fps))
                     for k in range(math.ceil(source_n * target_fps / source_fps))})
```

Check `source_fps > 0`, `0 < target_fps <= source_fps`, and a nonempty source. Decode in source order or verify that seeking returns exactly the requested source frame. With 60 fps and 5 fps, e.g., `i=1` refers to source frame 12 and time 0.2 s.
