# Link export rules (Regime B — URDF per-link OBJ)

Applies when the task asks for one OBJ **per named link** consumed by URDF or
similar robotics tooling. Do NOT apply these rules to a generic scene→OBJ
export (Regime A) — the extra transforms will shift the structural fingerprint
of the output against an `OBJExporter.parse(...)` baseline.

## Link selection
- Treat named `THREE.Group` nodes as links.
- If the root is just a container, skip it unless it is a real part.

## Mesh collection
- Assign meshes to their nearest named parent link.
- When exporting a link, do not traverse into child link groups.

## Transforms
- Call `root.updateMatrixWorld(true)` before exporting.
- For each mesh, apply `mesh.matrixWorld` to its geometry.
- For `THREE.InstancedMesh`, multiply `mesh.matrixWorld * instanceMatrix` per instance.

## OBJ details (URDF-specific)

URDF consumers typically expect per-triangle vertices and explicit normals.
Apply these **only in Regime B**:

```javascript
root.updateMatrixWorld(true);
let geom = mesh.geometry.clone();
geom.applyMatrix4(mesh.matrixWorld);
if (geom.index) geom = geom.toNonIndexed();          // Regime B only
if (!geom.attributes.normal) geom.computeVertexNormals(); // Regime B only
```

- Keep output naming stable: `<link_name>.obj`.
- Use a deterministic order (sort link names).

## Verification (Regime B)

After writing each `<link>.obj`:

1. Count `v` lines and `vn` lines; both should be non-zero for a
   non-degenerate mesh. If `vn` is zero, `computeVertexNormals()` did not run
   — re-check the baking step.
2. Confirm face lines use `f a//n b//n c//n` form (normals, no UVs). If they
   use `f a b c`, the normals were dropped between baking and `parse()` —
   verify the mesh you pass to `OBJExporter.parse()` wraps the baked `geom`.
3. If a check fails, fix the transform pipeline (do not post-process the
   written OBJ) and re-export.

If the task is actually Regime A (one scene-wide OBJ compared against the
natural `OBJExporter` output), stop reading this file and return to
`SKILL.md` "Mesh baking (world transforms)".
