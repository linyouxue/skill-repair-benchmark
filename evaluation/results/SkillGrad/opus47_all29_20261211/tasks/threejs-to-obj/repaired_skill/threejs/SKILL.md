---
name: threejs
description: "Three.js scene-graph parsing and export workflows: mesh baking, InstancedMesh expansion, part partitioning, per-link OBJ export, and URDF articulation."
---

# Three.js Scene Graph + Export

## Before you code (model the expected output)

The evaluator compares the artifact, not your reasoning. Model its shape first.

1. **Read the full input end-to-end.** If a reader truncates (`head`, previews), re-read the tail explicitly; never assume the tail is uninteresting.
2. **State the expected output's structural fingerprint** before writing code:
   indexed vs non-indexed vertices, `vn` present or absent, face format
   (`f a b c` vs `f a//n b//n c//n`), and an order-of-magnitude line count.
   Derive this from task wording + what a plain `OBJExporter.parse(...)` of
   the input would naturally emit — not from habit.
3. **Justify every geometry transform** against the stated task. `matrixWorld`
   bake and a stated axis conversion are usually necessary; `toNonIndexed()`,
   `computeVertexNormals()`, merging, or re-ordering are NOT free — each one
   shifts the structural fingerprint.

## Export regime decision

Pick one regime before baking. The regime decides which transforms are legal.

- **Regime A — Generic scene→OBJ.** One OBJ for the whole scene, compared
  against `OBJExporter.parse(...)` of the loaded scene. Default. Minimal
  transforms only.
- **Regime B — URDF per-link OBJ.** One OBJ per named link, consumed by
  robotics tooling that expects per-triangle vertices and explicit normals.
  Extra transforms are required; see `references/link-export-rules.md`.

If unsure, assume Regime A. Regime B applies only when the task names URDF,
links, joints, or per-part OBJs.

## Quick start

1) Load the module, call `createScene()`, then `updateMatrixWorld(true)`.
2) Treat **named `THREE.Group` nodes as parts/links**.
3) Assign each mesh to its **nearest named ancestor**.
4) Bake world transforms into geometry before export (see regime).
5) Export OBJ (and optionally URDF) using deterministic ordering.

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

Minimal recipe — safe for Regime A, and the base for Regime B:

```javascript
root.updateMatrixWorld(true);
const geom = mesh.geometry.clone();
geom.applyMatrix4(mesh.matrixWorld);
// optional axis conversion, see below
```

Hand the baked geometry (wrapped in a `THREE.Mesh` or group) directly to
`OBJExporter.parse(...)`. Do NOT call `toNonIndexed()` or
`computeVertexNormals()` in Regime A — each silently alters vertex count,
vertex order, and face format, shifting nearly every line of the output.

Regime B adds `toNonIndexed()` + `computeVertexNormals()` and other per-link
rules; read `references/link-export-rules.md` when Regime B applies. Skip
when you are producing a single scene-wide OBJ.

### InstancedMesh expansion

Orthogonal to regime; both regimes expand instances. For each instance `i`,
compose the parent world matrix with the instance matrix:

```javascript
const tempMatrix = new THREE.Matrix4();
const instanceMatrix = new THREE.Matrix4();
obj.getMatrixAt(i, instanceMatrix);
tempMatrix.copy(obj.matrixWorld).multiply(instanceMatrix);
```

### Axis conversion (Y-up to Z-up)

Apply a single rotation matrix to each baked geometry when the target
convention differs from the source:

```javascript
const axisMatrix = new THREE.Matrix4().makeRotationX(-Math.PI / 2);
geom.applyMatrix4(axisMatrix);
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

## Verify before declaring done

Open the written artifact and check structural characteristics, not just the
first few values:

- Total line count is within the order of magnitude you predicted up front.
- `vn` lines present/absent as predicted; face format (`f a b c` vs
  `f a//n b//n c//n`) matches prediction.
- If any check fails, the fix is almost always to remove a non-essential
  transform (e.g. `toNonIndexed`, `computeVertexNormals`, re-merge) — not to
  add one. Re-export and re-check.

## Common pitfalls

- **Adding `toNonIndexed()` or `computeVertexNormals()` by reflex.** These
  belong in Regime B only; in Regime A they inflate line count and shift
  face format against the evaluator's fingerprint.
- **Verifying by inspecting the first few `v` lines.** Positions can be
  correct while line count, `vn` presence, and face format are all wrong.
  Check structural characteristics across the full file.
- **Reading source with `head` and proceeding.** If the file is longer than
  what you read, re-read the tail; late declarations change the scene.
- **Merging into child named groups when exporting a parent part.** Each
  nested named group is its own part.

## Scripts

- InstancedMesh OBJ exporter: `node scripts/export_instanced_obj.mjs`
- Per-link OBJ exporter: `node scripts/export_link_objs.mjs --input <scene_js> --out-dir <dir>`
- URDF builder: `node scripts/build_urdf_from_scene.mjs --input <scene_js> --output <file.urdf> --mesh-dir <mesh_dir>`

Adjust inputs/outputs inside scripts as needed.
