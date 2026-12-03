---
name: dyn-object-masks
description: "Recover visible dynamic-object silhouettes using parallax-aware multiframe motion cues, object-level segmentation, and visual review; export native-resolution sparse CSR masks."
---

# Goal

Output **the visible pixels of each independently moving object in the current sampled frame**, including quiet or textureless parts of a confirmed moving object. Do not output changed image pixels, the swept path, the previous silhouette, shadows, or a box around the object. A detected class (e.g. vehicle) is not evidence of motion. Conversely, an object need not belong to a detector class: cloth can flutter while its attachment is fixed.

Use `sampling-and-indexing` for the sample IDs. Keep the camera-label fit separate from the mask fit; a good motion label does not imply that its global transform aligns the whole scene. Use `output-validation` after export.

# Workflow

1. **Inspect the clip before selecting a background model.** Generate an ordered contact sheet or crops and inspect consecutive frames, not just the first one. Find stationary anchors at different depths, candidate moving objects, and occlusions. For example, a parked vehicle, curb, pole and a close display may move by very different amounts as the camera advances; their different apparent shifts do not make them independently moving. Check whether features move *relative to their local supports* and whether object shape/pose changes. Ignore changing reflections on parked vehicles.
2. **Compute motion proposals in current-frame coordinates.** Use references on both sides where available, with short and longer offsets (start with 0.10 and 0.20 s). Use reliable tracks on spatially distributed background, not a foreground-heavy fit. With translation and depth variation, use a robust fundamental matrix and distance of a correspondence to its epipolar constraint; displacement *along* the constraint can be static parallax. A homography is suitable if consistently supported across the scene (pure rotation, roughly planar scene). For a stable camera, prioritize small residual displacements with texture/confidence checks. Match the current frame to each reference (no previous-frame ghost), reject unreliable and out-of-view correspondences, and skip cuts or failed fits. Work at higher resolution or use crops for distant actors. Review frame 0 with later frames, and the last frame with earlier frames; neither is automatically empty.
3. **Identify moving instances, then recover their silhouettes.** Motion evidence is a seed, not a final mask. Audit persistent seeds on known static structures, and use color, boundaries or a prompted image/video segmenter to extend verified seeds to full object silhouettes. If no segmenter is installed, use the seeded GrabCut or polygon workflow below. Add weak/flat parts and small independently moving objects that the motion proposals miss. Do not fill gaps between touching neighbors, region holes that are background, or occluded parts. Near a depth edge, verify the object interior or track attachment points; the thin ring around an occlusion is not itself an object. At a frame edge, trace the visible portion up to the edge; loss of correspondence does not imply empty background.
4. **Use temporal identity, not voting across fixed pixels.** If an object is confirmed by motion before/after the current sample, preserve its visible silhouette over brief quiet or low-confidence intervals. Compare neighboring crops at several offsets; if propagating a keyframe mask, warp with *object* flow into the new frame, re-snap to the new boundaries and check against the unwarped image. Do not carry it past exit, cut or occlusion. In a short clip, inspect every sampled frame; for longer clips inspect contact sheets plus transitions, area jumps, empty masks and new tracks. Explicitly correct ghost edges, static clusters and missing small instances, not just global area or a threshold.
5. **Export at native resolution.** Union the verified visible masks in each sample, preserve `[H, W]`, and write `f_{i}_data`, `f_{i}_indices`, `f_{i}_indptr`. Zero foreground must be an explicit reviewed decision or the result of no supported instance, not an unavailable comparison or default endpoint. Format checks alone do not validate mask quality.

# Runnable local workflow (NumPy and OpenCV 4.x with DIS and USAC)

Run these as a starting point, not a replacement for inspection. Paths below assume the supplied skill tree location; adjust if the skill is mounted elsewhere.

```bash
MASK_SKILL=/work/skills/dyn-object-masks
python3 "$MASK_SKILL/scripts/motion_evidence.py" /root/input.mp4 /tmp/motion-review --fps 5
ffmpeg -loglevel error -framerate 5 -i /tmp/motion-review/overlays/%04d.png \
  -vf 'scale=320:-1,tile=3x4' -y /tmp/evidence-%02d.jpg
```

- `frames/` and `seeds/` are native-size PNGs named by **sample index**; `samples.csv` maps these to source frame IDs. `overlays/` shows red repeated cues and amber weak cues. Load the sheets with the available image viewer and examine `frames/` or crops at native resolution when the sheet is ambiguous.
- Read `pairs.csv`: consistently much better held-out support for F than H is evidence that one plane does not explain the clip. Repeated `unreliable` pairs are a reason to use other lags, separate shots, track known static regions, or review the objects directly, not a reason to make masks empty. Low-texture, reflective, or newly revealed areas can still fool motion even with cycle consistency. Epipolar evidence is weak near the epipole or for object motion along epipolar lines; zoom into the local sequence and compare against nearby scene geometry. Use `--width 960` or `--width 1280` and/or `--lags .10 .20 .35` on small/slower objects when correspondences remain reliable. Run in a fresh directory for each trial.
- If you do not already have candidate silhouettes, run `python3 "$MASK_SKILL/scripts/draft_masks.py" /tmp/motion-review /tmp/mask-drafts`. This groups *repeatable* seeds and uses bounded GrabCut to add missing interiors. It produces binary PNGs and `/tmp/mask-drafts/review.json`, a template pointing to them. Run the exporter once to see the draft overlay. **Do not treat draft masks as reviewed**: weak-only instances and changing silhouettes, especially exits and deformations, often need replacement. If no image viewing is available, prefer these appearance-refined estimates to raw residuals, inspect pair support and per-frame area changes numerically, try appropriate lags/resolutions, and state that fine boundaries could not be verified. Do not invent object coordinates.

## Review entries

Construct or edit a scratch `review.json` covering every sample. Use an imported binary image (native size; relative to the review JSON), one or more polygons, or one or more tightly bounded segmented boxes. The coordinates below illustrate the schema, **not** an annotation of the input. `box` is `[x0,y0,x1,y1)` (exclusive right and bottom), while polygons use native-image pixel `(x,y)` vertices. Use actual motion-confirmed pixels for `include` and clearly static pixels for `exclude`. If a seed overlaps a static object, do not put that area in an `include` scribble. Clip polygons to the image and account for the offset and scale of any crop you used to read the points.

```json
{
  "0": [{"polygon": [[20,20],[48,20],[50,57],[18,57]], "holes": []}],
  "1": [{"box": [19,18,52,62], "include": [[[25,25],[37,25],[37,40],[25,40]]], "exclude": []}],
  "2": {"mask": "refined_0002.png"},
  "3": []
}
```

For a short clip, revise problems directly at the corresponding index; a polygon can fix a clipped or deforming object where GrabCut stops at a texture edge. For automatic instance masks, intersect the evidence with the tracked instance and verify independent motion; export the **whole visible instance**, not the intersection. Use `[]` only after a frame is found empty.

```bash
python3 "$MASK_SKILL/scripts/finish_masks.py" /tmp/motion-review /tmp/mask-drafts/review.json \
  /root/pred_dyn_masks.npz --overlays /tmp/mask-check
```

Review the **green final-mask overlays** in `/tmp/mask-check/` before handing off. Iterate on the review entries and re-export. Keep diagnostics and scratch files out of the deliverable paths. Neither the seed generator nor the exporter assigns camera motion labels.

## Lightweight fallback for a planar or stationary shot

When no dense-flow tool is available, warp each reference and an all-ones valid-region image to the current view; compare only valid pixels. Use robust thresholding (median + 3 scaled MAD, with a noise floor), remove isolated noise, and compare forward/backward cues. This gives **proposals only**. In a depth-varying scene, do not try to fix static parallax by morphology or raising the threshold indiscriminately: distant motion will disappear before strong close-range residuals. Check local object/anchor motion or use the epipolar workflow instead.
