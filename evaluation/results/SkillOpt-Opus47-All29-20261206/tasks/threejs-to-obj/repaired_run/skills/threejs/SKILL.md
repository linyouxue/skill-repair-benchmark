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
// WARNING: The next two calls are ONLY appropriate for per-part URDF export.
// For whole-scene OBJ export where geometry equivalence (e.g. Chamfer distance)
// is checked against a ground-truth OBJ, DO NOT call toNonIndexed() or
// computeVertexNormals() — they change vertex counts/positions and will fail
// equivalence checks. See 'Whole-scene OBJ export' section below.
// if (geom.index) geom = geom.toNonIndexed();
// if (!geom.attributes.normal) geom.computeVertexNormals();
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


## Whole-scene OBJ export (Z-up, Blender-ready)

Use this flow when the task asks for a single OBJ that preserves every originally defined 3D position (distinct from per-part/URDF export above). Canonical recipe also lives in `obj-exporter/SKILL.md`.

**Rules — read carefully:**

1. **Do NOT filter by named groups.** Export every mesh under `root`, including meshes that are NOT descendants of a named `THREE.Group`. The part-partitioning logic earlier in this skill is for URDF export ONLY. Filtering here drops geometry and fails Chamfer checks (symptom: output vertex count much smaller than ground truth).
2. **Apply axis conversion at the ROOT before baking.** Set `root.rotation.x = -Math.PI / 2` BEFORE `root.updateMatrixWorld(true)`. This propagates uniformly into every descendant's `matrixWorld`, including `InstancedMesh` children. Never apply the axis rotation per-mesh after baking — it double-transforms nested/instanced meshes.
3. **Preserve topology exactly.** Only `geom.clone()` + `applyMatrix4(mesh.matrixWorld)`. Do NOT call `toNonIndexed()` or `computeVertexNormals()`.
4. **Expand `InstancedMesh`** into one baked `THREE.Mesh` per instance (iterate `count`, `getMatrixAt(i, m)`, compose with `obj.matrixWorld`, clone geometry, `applyMatrix4`, add as Mesh under same parent, then hide the original with `obj.visible = false`). `OBJExporter` does not expand instances natively.
5. **Prefer `OBJExporter.parse(root)`** on the original hierarchy after in-place baking, rather than rebuilding a flat `Group` of replacement meshes (flattening risks dropping meshes outside named parts or losing InstancedMesh instances).

```javascript
import * as THREE from 'three';
import { OBJExporter } from 'three/examples/jsm/exporters/OBJExporter.js';
import { createScene } from './data/object.js';
import fs from 'fs';

const root = createScene();
root.rotation.x = -Math.PI / 2;     // Y-up -> Z-up, applied at root
root.updateMatrixWorld(true);        // propagates to all descendants

// Expand InstancedMesh (OBJExporter does not handle it)
const m = new THREE.Matrix4();
const toExpand = [];
root.traverse((obj) => { if (obj.isInstancedMesh) toExpand.push(obj); });
for (const inst of toExpand) {
  for (let i = 0; i < inst.count; i++) {
    inst.getMatrixAt(i, m);
    const world = new THREE.Matrix4().multiplyMatrices(inst.matrixWorld, m);
    const g = inst.geometry.clone();
    g.applyMatrix4(world);
    const mesh = new THREE.Mesh(g, inst.material);
    inst.parent.add(mesh);
  }
  inst.visible = false;
}

const objString = new OBJExporter().parse(root);
fs.mkdirSync('/root/output', { recursive: true });
fs.writeFileSync('/root/output/object.obj', objString);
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
