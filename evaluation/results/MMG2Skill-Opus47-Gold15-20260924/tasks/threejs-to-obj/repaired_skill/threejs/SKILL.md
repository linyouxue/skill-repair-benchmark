---
name: threejs
description: 'Three.js scene-graph parsing and export workflows: mesh baking, InstancedMesh
  expansion, part partitioning, single-file and per-part OBJ export, and URDF articulation.'
---

# Three.js Scene Graph + Export
## Quick start
1) Load the module, call `createScene()`, then `updateMatrixWorld(true)`.
2) Treat **named `THREE.Group` nodes as parts/links**.
3) Assign each mesh to its **nearest named ancestor**.
4) Bake world transforms into geometry before export.
5) Export a single merged (or concatenated) OBJ that covers **every** mesh, then verify coverage and winding.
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
Always bake transforms before export, and always de-index so a mirrored scale flips winding per-triangle rather than corrupting shared vertices:
```javascript
root.updateMatrixWorld(true);
let geom = mesh.geometry.clone();
geom.applyMatrix4(mesh.matrixWorld);
if (geom.index) geom = geom.toNonIndexed();
if (!geom.attributes.normal) geom.computeVertexNormals();
```
**Mirrored / negative scales.** A negative component (e.g. `scale.set(1.2, 0.5, -0.8)`) inverts triangle orientation. Detect it from the determinant of the world matrix and reverse index order where needed:
```javascript
const det = mesh.matrixWorld.determinant();
if (det < 0 && geom.index) geom.setIndex(
  Array.from(geom.index.array).reverse()  // or swap two indices per triangle
);
```
Since you de-index first, reverse the triangle list in chunks of 3 instead:
```javascript
function reverseWinding(nonIndexed) {
  const pos = nonIndexed.attributes.position.array;
  for (let i = 0; i < pos.length; i += 9) {
    for (let k = 0; k < 3; k++) {
      const a = i + k, b = i + 3 + k, c = i + 6 + k;
      const t = pos[a]; pos[a] = pos[c]; pos[c] = t;
    }
  }
  nonIndexed.attributes.position.needsUpdate = true;
}
if (det < 0) reverseWinding(geom);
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
## Export and verification
- Collect meshes owned by the part, or for a single-file export traverse **all** meshes of the root.
- **Do not traverse into child named groups** when exporting a per-part OBJ.
- Merge baked geometries and write the target file.
- Then verify, not just file size:
  1. `meshCount` traversed equals the number of `o` lines written (or the number of merged chunks).
  2. Every named group you expect (`meridian_arch`, `globe_sphere`, `pins`, …) contributed at least one mesh — assert this in the script, e.g. `if (partCount[name] === 0) throw new Error('missing ' + name)`.
  3. Vertex bounding box matches the expected extent after the axis rotation, so a Z-up conversion or packed coordinate cannot silently pass as "non-empty file".
  4. No zero-area triangles: check every triangle's normal has non-zero length.
```javascript
// quick coverage assertion
const seen = new Map();
root.traverse((o) => { if (o.isMesh) { const n = o.name || '(unnamed)'; seen.set(n, (seen.get(n) || 0) + 1); } });
console.log('meshes:', seen.size, [...seen]);
```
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
