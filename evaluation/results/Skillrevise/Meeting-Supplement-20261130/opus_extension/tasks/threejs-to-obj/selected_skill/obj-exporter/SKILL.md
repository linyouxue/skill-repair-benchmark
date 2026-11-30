# three-js-to-blender-obj

## Purpose
Convert a Three.js-defined 3D object into a Wavefront `.obj` file that imports cleanly into Blender's Z-up world by applying a single -90 degree X rotation at the root before export. The skill prescribes a discover/validate/act/verify workflow so the exporter is driven by the actual module surface, not guessed APIs.

## When to Use
Use when a task supplies a Three.js source file (for example `/root/data/object.js`) and requires producing an OBJ at a specific output path (for example `/root/output/object.obj`) that preserves original local coordinates but lives in Blender Z-up space.

## Procedure
- Discover the module surface. Read the Three.js source and run `grep -nE 'export|module.exports|new THREE\.' <source>` to identify how the root object is exposed: named export, default export, factory function, or side-effect built scene. Record the exact symbol name and whether it returns an `Object3D`, `Scene`, `Group`, `Mesh`, or similar. If nothing is exported, plan to require the file for its side effects and collect top-level objects into a Group.
- Validate environment and inputs. Confirm Node has `three` available (install if missing), set `"type": "module"` in a local `package.json`, and `mkdir -p` the output directory. Confirm the source file is readable and the discovered entrypoint actually yields a non-null `Object3D` whose `children.length > 0` or whose own geometry is defined.
- Act: build, rotate once at the root, export. Instantiate the root via the discovered entrypoint. Create `const parent = new THREE.Group(); parent.add(root); parent.rotation.x = -Math.PI/2; parent.updateMatrixWorld(true);`. Then `const obj = new OBJExporter().parse(parent);` and `fs.writeFileSync(outputPath, obj)`. Do NOT apply per-geometry axis rotations; the single parent rotation plus `updateMatrixWorld(true)` is what bakes Y-up to Z-up during export.
- Verify objectively. Assert the file exists and is non-empty at the exact task-specified path. Reload it and assert it contains at least one `^v ` line and at least one `^f ` line. Pick one known source-space vertex `(x,y,z)` and confirm it appears in the OBJ as approximately `(x, -z, y)` (the -90 degree X rotation mapping). Only declare success after these checks pass.

## Constraints / Pitfalls
- Never assume an export name such as `createScene`; always discover it from the source before writing the exporter script. If the file only has side effects, load it with dynamic `import()` and collect objects into a Group.
- Apply the -90 degree X rotation exactly once, at a wrapping root, before export. Do not multiply per-mesh matrices by an axis-conversion matrix, and do not rotate after calling `exporter.parse`.
- Traverse for all renderable types when needed (`Mesh`, `SkinnedMesh`, `Line`, `Points`), not just `instanceof THREE.Mesh`; prefer the OBJExporter's own traversal by passing the wrapping root rather than hand-filtering.
- Write to the exact output path specified by the task; do not relocate it. If the write fails, inspect permissions and parent directory existence instead of changing the path.
- Do not declare success from narrative reasoning or a single eyeballed vertex alone; the verify step's file existence, `v`/`f` line counts, and sample-vertex mapping check are mandatory.
- Keep the script free of hard-coded vertex counts, bounding boxes, or task-instance literals; checks must be structural, not memorized.