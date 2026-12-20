---
name: threejs
description: "Three.js scene-graph parsing and export workflows: mesh baking, InstancedMesh expansion, part partitioning, per-link OBJ export, and URDF articulation."
---

# Three.js Scene Graph + Export

## Quick start

1) Load the module, call `createScene()`, then `updateMatrixWorld(true)`.
2) Treat **named `THREE.Group` nodes as parts/links**.
3) Assign each mesh to its **nearest named ancestor**.
4) Bake world transforms into geometry before export.
5) Export per-part OBJ (and optionally URDF) using deterministic ordering.

## Scene graph essentials

```
Object3D (root)
├── Group (part)
│   ├── Mesh
│   └── Group (child part)
│       └── Mesh
└── Group (another part)
    └── Mesh
```

- `THREE.Scene` / `THREE.Object3D`: containers
- `THREE.Group`: logical part (no geometry)
- `THREE.Mesh`: geometry + material
- `THREE.InstancedMesh`: one geometry repeated by a per-instance matrix

## Part partitioning rules

- Parts are **named groups** at any depth.
- Each mesh belongs to the **nearest named ancestor**.
- Nested named groups are separate parts; **do not merge** their meshes into parents.
- Skip empty parts; sort part names for determinism.
- **Never drop meshes that hang directly off the root or off unnamed groups.**
  If the root is a named container, either include it as a part or attach such
  orphan meshes to a synthetic part so their geometry is not lost.

```javascript
function buildPartMap(root) {
  const parts = new Map();
  root.traverse((obj) => {
    if (obj.isGroup && obj.name) parts.set(obj.name, { group: obj, meshes: [] });
  });
  root.traverse((obj) => {
    if (!obj.isMesh) return;
    let parent = obj.parent;
    while (parent && !(parent.isGroup && parent.name)) parent = parent.parent;
    if (parent && parts.has(parent.name)) parts.get(parent.name).meshes.push(obj);
  });
  return Array.from(parts.values()).filter((p) => p.meshes.length > 0);
}
```

## Mesh baking (world transforms)

Always bake transforms before export. Use a fresh (identity-transform) wrapper
mesh for the result: `OBJExporter` applies `matrixWorld` again on top of baked
vertices, so reusing a mesh that still carries `position`/`rotation`/`scale`
**double-applies** the transform.

```javascript
root.updateMatrixWorld(true);
let geom = mesh.geometry.clone();
geom.applyMatrix4(mesh.matrixWorld);
if (geom.index) geom = geom.toNonIndexed();
if (!geom.attributes.normal) geom.computeVertexNormals();
```

### InstancedMesh expansion

`InstancedMesh` is treated as one mesh by `mesh.isMesh`, but the exporter only
renders the base geometry. Expand each instance explicitly:

```javascript
const tempMatrix = new THREE.Matrix4();
const instanceMatrix = new THREE.Matrix4();
obj.getMatrixAt(i, instanceMatrix);
tempMatrix.copy(obj.matrixWorld).multiply(instanceMatrix);
```

### Axis conversion (Y-up to Z-up)

Three.js is Y-up; Blender is Z-up. The standard mapping is
`(x, y, z) -> (x, -z, y)`, i.e. a **+90° rotation about X**:

```javascript
const axisMatrix = new THREE.Matrix4().makeRotationX(Math.PI / 2); // +90°
geom.applyMatrix4(axisMatrix); // (0,1,0)->(0,0,1), (1,2,3)->(1,-3,2)
```

A **-90° X** rotation maps up `(0,1,0)` to `(0,0,-1)`, which points the model
upside down; it is only correct if the source was already Z-up. When a task
explicitly names a sign, follow the task, but **confirm the result numerically**
before trusting it. Never assume "-90° == Y-up to Z-up". Run the checker instead
of eyeballing one vertex:

```bash
# source Y extent, e.g. from the scene's bounding box before rotation:
node scripts/check_obj_orientation.mjs --obj out.obj --expect up-plus-z --src-min-y <minY> --src-max-y <maxY>
# exit 0 = matches, 1 = mismatch, 3 = inconclusive (missing --src-*)
```

See the `obj-exporter` skill for the underlying recipe.

## Per-part OBJ export

- Collect meshes owned by each part.
- **Do not traverse into child named groups** when exporting a part.
- Merge baked geometries per part and write `<part>.obj`.

Reference: `references/link-export-rules.md`.

## Relation between Three.js and URDF articulation

- Use named groups as links.
- Parent is the nearest named ancestor link.
- Joint type defaults to `fixed` unless evidence suggests `revolute`/`prismatic`.
- Sort link and joint names for determinism.
- Emit exactly **one root link** and a connected tree, or URDF parsers reject
  the file. Include each joint's `<origin xyz>` (child position relative to its
  parent) when positions matter, and use `mesh filename` paths exactly as the
  task specifies.

References:
- `references/joint-type-heuristics.md`
- `references/urdf-minimal.md`

## Scripts

- InstancedMesh-capable whole-scene OBJ exporter:
  `node scripts/export_instanced_obj.mjs --input <scene_js> --output <file.obj> [--axis none|zup|-zup]`
- Per-link OBJ exporter: `node scripts/export_link_objs.mjs --input <scene_js> --out-dir <dir> [--include-root] [--axis none|zup|-zup]`
- URDF builder: `node scripts/build_urdf_from_scene.mjs --input <scene_js> --output <file.urdf> --mesh-dir <mesh_dir>`
- Orientation checker: `node scripts/check_obj_orientation.mjs --obj <file.obj> --expect up-plus-z|up-minus-z --src-min-y N --src-max-y N`

Both OBJ scripts accept `--axis` and pass no rotation by default; `zup` = +90° X,
`-zup` = -90° X. Each prints the exported bounding box. Both fail loudly (non-zero
exit) on an empty scene, an unknown `--axis`, or a failed merge, rather than
writing a silently empty or partial OBJ. Adjust inputs/outputs as needed.
