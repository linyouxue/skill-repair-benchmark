# Link export rules

## Link selection
- Treat named `THREE.Group` nodes as links.
- If the root is just a container, skip it unless it is a real part.
- **Do not lose meshes** whose nearest named ancestor is the root or an unnamed
  group. Write them to the root link (`--include-root`) or a dedicated orphan
  link; dropping them silently produces an incomplete asset.

## Mesh collection
- Assign meshes to their nearest named parent link.
- When exporting a link, do not traverse into child link groups.
- Expand `THREE.InstancedMesh` per instance; it is otherwise a single mesh.

## Transforms
- Call `root.updateMatrixWorld(true)` before exporting.
- For each mesh, apply `mesh.matrixWorld` to its geometry.
- For `THREE.InstancedMesh`, multiply `mesh.matrixWorld * instanceMatrix` per instance.
- Put baked geometry on a **fresh, identity-transform** wrapper mesh before
  handing it to `OBJExporter` (which applies `matrixWorld` again). Reusing a
  mesh that still carries its transform double-applies position/scale.

## Axis conversion
- Three.js is Y-up, Blender is Z-up. The standard mapping is
  `(x, y, z) -> (x, -z, y)` = **+90° about X**, not -90°.
- -90° about X maps up `(0,1,0) -> (0,0,-1)` and inverts the model. Follow the
  task if it names a sign, but verify the bounding-box sign afterward.

## OBJ details
- Ensure normals exist (`computeVertexNormals()` if missing).
- Keep output naming stable: `<link_name>.obj`.
- Use a deterministic order (sort link names).
- Normalize geometry before merging: de-index all, and keep the same attribute
  set (e.g. `position` + `normal`) so `mergeGeometries` never returns `null`.
