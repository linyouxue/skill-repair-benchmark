# Three.js to Blender OBJ Export

## Purpose
Convert a Three.js scene defined in a JavaScript/ES module into a Wavefront OBJ file suitable for Blender import, preserving every mesh's original world-space position and orientation. Covers whole-scene export (default) and, as a secondary branch, per-part export, with mandatory expansion of non-plain-Mesh nodes and a coverage-based verification before finalizing.

## When to Use
The task provides a Three.js source file (for example a scene factory or `createScene`-style module) and asks for one or more OBJ files that Blender can import, typically requiring Z-up orientation. Use this skill when the contract is "produce OBJ at path X that reproduces the source scene's geometry" rather than runtime rendering.

## Procedure
- Discover inputs and contract.
- Read the source JS to find the scene entrypoint (for example `createScene`, `buildScene`, default export) and any helpers.
- Grep the source for node types that need special handling: `InstancedMesh`, `SkinnedMesh`, `LOD`, `Points`, `Line`, `Sprite`.
- Confirm the exact required output path, orientation requirement (Y-up vs Z-up), and whether the task wants a single OBJ or per-part OBJs. Default to single whole-scene OBJ unless the task explicitly asks for partitioning.
- Verify `three` and any exporter module are importable in the current Node environment before writing a full script; if ESM/CJS or version mismatches appear, resolve them first (dynamic `import()`, package install, or local vendored copy) rather than switching tools silently.
- Load scene and normalize transforms.
- Instantiate the scene (await if async), then call `root.updateMatrixWorld(true)` once.
- Do not mutate the live scene graph until after enumeration; clone geometries when baking.
- Enumerate and expand all renderable geometry (mandatory precondition).
- Traverse the scene and collect a flat list of `{geometry, worldMatrix, name}` entries.
- For `THREE.InstancedMesh`: for each `i` in `[0, count)`, compute `worldMatrix = mesh.matrixWorld * getMatrixAt(i)` and emit one entry per instance. Do not pass raw InstancedMesh to any exporter.
- For `SkinnedMesh`: bake current pose if required, otherwise treat as Mesh with `matrixWorld`.
- For `LOD`: pick the highest-detail level (or the task-specified level) and emit once.
- Skip non-surface nodes (`Points`, `Line`, `Sprite`) unless the task contract requires them; log the decision.
- Record `expected_mesh_count` and `expected_vertex_count` (sum of position attribute counts after `toNonIndexed`). Log both before writing output.
- Bake, orient, and serialize.
- For each entry: `geom = geometry.clone(); geom.applyMatrix4(worldMatrix); if (geom.index) geom = geom.toNonIndexed(); if (!geom.attributes.normal) geom.computeVertexNormals();`
- Apply the axis conversion exactly once per geometry when Z-up output is required: `geom.applyMatrix4(new THREE.Matrix4().makeRotationX(-Math.PI / 2));`
- Build the OBJ manually by concatenating per-entry blocks (`o <name_i>\n`, then `v`, `vn`, `f` lines with a running vertex offset). Manual concatenation is preferred over `OBJExporter.parse` because it guarantees instance coverage; if `OBJExporter` is used, it must be fed a fresh `THREE.Group` populated with one plain `THREE.Mesh` per expanded entry whose geometry is already baked.
- Ensure the output directory exists (`fs.mkdirSync(dir, {recursive: true})`) and write to the exact task-specified path. Do not redirect the path on failure; diagnose permissions or mount issues first.
- Verify against the verifier contract before claiming done.
- Assert the file exists and is non-empty at the exact required path.
- Re-read the OBJ as text. Count `^o ` (or `^g `) blocks and `^v ` lines. Assert `groups >= expected_mesh_count` and `vertices == expected_vertex_count`.
- Sample at least 3 vertices from distinct entries, including at least one that originated from an expanded `InstancedMesh` instance. Transform the corresponding source vertex through `worldMatrix` and the Z-up rotation and assert agreement within `1e-5` absolute or `1e-4` relative.
- Log `OBJ verification OK: groups=<k>, vertices=<v>, sampled=<m>/<m> match`. If any assertion fails, fix the pipeline (usually missed expansion or double-applied rotation); do not loosen the tolerance.

## Constraints / Pitfalls
- Never pass a raw `InstancedMesh`, `SkinnedMesh`, or `LOD` to `OBJExporter.parse`; expansion in step 3 is mandatory and must precede any serialization.
- Apply the Y-up to Z-up rotation exactly once, after world-transform baking, and only when the task contract requires Z-up. Double-rotation and premature rotation both corrupt positions silently.
- Do not switch the output path, filename, or format if a write fails; investigate the environment (mounts, permissions, directory existence) and keep the task-specified path.
- Single-vertex or vertex-count-only sanity checks are insufficient. The verification in step 5 (groups + total vertices + multi-vertex position match including an instance) is the minimum bar.
- Per-part/per-link OBJ export and URDF articulation are a separate branch; only take that path when the task explicitly asks for partitioned outputs or joints. Otherwise keep one consolidated OBJ.
- Keep the procedure deterministic: sort entry names or use a stable traversal order so repeated runs produce byte-identical OBJs when possible.