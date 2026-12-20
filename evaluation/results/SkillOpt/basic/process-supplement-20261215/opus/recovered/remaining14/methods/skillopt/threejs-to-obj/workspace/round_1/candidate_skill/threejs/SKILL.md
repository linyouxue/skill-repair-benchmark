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

## Part partitioning rules

- Parts are **named groups** at any depth.
- Each mesh belongs to the **nearest named ancestor**.
- Nested named groups are separate parts; **do not merge** their meshes into parents.
- Skip empty parts; sort part names for determinism.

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

Always bake transforms before export:

```javascript
root.updateMatrixWorld(true);
let geom = mesh.geometry.clone();
geom.applyMatrix4(mesh.matrixWorld);
// NOTE: Do NOT call geom.toNonIndexed() or geom.computeVertexNormals() here
// if the task requires preserving original geometry/topology (e.g. OBJ
// equivalence tests). Those calls change vertex counts and will fail
// geometric-equivalence (Chamfer-distance) checks.
```

### InstancedMesh expansion

```javascript
const tempMatrix = new THREE.Matrix4();
const instanceMatrix = new THREE.Matrix4();
obj.getMatrixAt(i, instanceMatrix);
tempMatrix.copy(obj.matrixWorld).multiply(instanceMatrix);
```

### Axis conversion (Y-up to Z-up)

```javascript
const axisMatrix = new THREE.Matrix4().makeRotationX(-Math.PI / 2);
geom.applyMatrix4(axisMatrix);
```


## Whole-scene OBJ export (Z-up)

Use this flow when the task asks for a single OBJ that preserves every originally defined 3D position (e.g. Blender import with a -90° X-rotation into Z-up). This is distinct from per-part/URDF export above.

Rules:

1. **Include every mesh.** Traverse the whole root and export every `THREE.Mesh` and every `THREE.InstancedMesh` instance. Do NOT filter by named groups and do NOT drop meshes that sit outside named parts.
2. **Apply axis conversion at the root, before baking.** Set `root.rotation.x = -Math.PI / 2` (or multiply an axis matrix into `root.matrix`), THEN call `root.updateMatrixWorld(true)`. This bakes the Y-up→Z-up rotation uniformly into every descendant's `matrixWorld`. Do NOT apply the axis rotation per-mesh after baking — that double-transforms instanced/nested meshes and desyncs sibling positions.
3. **Preserve topology exactly.** Do NOT call `geometry.toNonIndexed()` or `geometry.computeVertexNormals()` during export; both change vertex counts/positions and will fail Chamfer-distance equivalence tests. Just `clone()` and `applyMatrix4(mesh.matrixWorld)`.
4. **Prefer exporting the original hierarchy.** Pass `root` directly to `OBJExporter.parse(root)` after baking world matrices into geometries in place, rather than rebuilding a flat `THREE.Group` of replacement meshes (flattening risks losing InstancedMesh instances and meshes outside named groups).
5. **Expand `InstancedMesh`** into one baked mesh per instance:

```javascript
if (obj.isInstancedMesh) {
  const m = new THREE.Matrix4();
  for (let i = 0; i < obj.count; i++) {
    obj.getMatrixAt(i, m);
    const world = new THREE.Matrix4().multiplyMatrices(obj.matrixWorld, m);
    const g = obj.geometry.clone();
    g.applyMatrix4(world);
    exportRoot.add(new THREE.Mesh(g, obj.material));
  }
}
```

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

References:
- `references/joint-type-heuristics.md`
- `references/urdf-minimal.md`

## Scripts

- InstancedMesh OBJ exporter: `node scripts/export_instanced_obj.mjs`
- Per-link OBJ exporter: `node scripts/export_link_objs.mjs --input <scene_js> --out-dir <dir>`
- URDF builder: `node scripts/build_urdf_from_scene.mjs --input <scene_js> --output <file.urdf> --mesh-dir <mesh_dir>`

Adjust inputs/outputs inside scripts as needed.
