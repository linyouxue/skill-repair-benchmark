---
name: obj-exporter
description: Three.js OBJExporter utility for exporting 3D geometry to Wavefront OBJ format. Use when converting Three.js scenes, meshes, or geometries to OBJ files for use in other 3D software like Blender, Maya, or MeshLab.
---

# OBJExporter Guide

## ⚠️ Canonical Blender-compatible OBJ export (READ FIRST)

If the task is "export a Three.js scene to an OBJ for Blender (Z-up) and preserve all original 3D positions", use **exactly** this pipeline. Do not deviate.

```javascript
import * as THREE from 'three';
import { OBJExporter } from 'three/examples/jsm/exporters/OBJExporter.js';
import fs from 'fs';
import path from 'path';
import { createScene } from '/root/data/object.js';

// 1. Build the scene.
const root = createScene();

// 2. Y-up (Three.js) -> Z-up (Blender): rotate root -90° around X
//    BEFORE any updateMatrixWorld call, so it propagates to every descendant.
root.rotation.x = -Math.PI / 2;

// 3. Bake world matrices for the whole hierarchy.
root.updateMatrixWorld(true);

// 4. Expand every InstancedMesh into individual baked Meshes.
//    OBJExporter does NOT expand InstancedMesh; instances would be lost.
const tmp = new THREE.Matrix4();
const toExpand = [];
root.traverse((obj) => { if (obj.isInstancedMesh) toExpand.push(obj); });
for (const inst of toExpand) {
  for (let i = 0; i < inst.count; i++) {
    inst.getMatrixAt(i, tmp);
    const world = new THREE.Matrix4().multiplyMatrices(inst.matrixWorld, tmp);
    const g = inst.geometry.clone();
    g.applyMatrix4(world);
    const mesh = new THREE.Mesh(g, inst.material);
    inst.parent.add(mesh);
  }
  inst.visible = false; // hide original so it isn't double-exported
}

// 5. Export the ORIGINAL root directly. Do NOT build a flat replacement Group.
const objString = new OBJExporter().parse(root);

// 6. Write to disk.
const outPath = '/root/output/object.obj';
fs.mkdirSync(path.dirname(outPath), { recursive: true });
fs.writeFileSync(outPath, objString);
```

### 🚫 Vertex-preservation rules (violating these fails Chamfer-distance checks)

- **Do NOT call `geometry.toNonIndexed()`** — expands indexed geometry and changes vertex count/order.
- **Do NOT call `geometry.computeVertexNormals()`** — overwrites existing normals and can alter the output.
- **Do NOT rebuild a flat `THREE.Group` of cloned meshes** — risks dropping meshes outside named groups and silently losing InstancedMesh instances. Pass the original `root` to `exporter.parse`.
- **Do NOT apply the -90° X rotation per-mesh after baking** — it double-transforms nested/instanced children. Apply it once at the root, then `updateMatrixWorld(true)`.
- **Do NOT filter meshes by name** — traverse and export everything; `OBJExporter` handles `Mesh` traversal itself (only `InstancedMesh` needs manual expansion).

## Basic Structure

OBJ is a text-based 3D geometry format:

```
# Comment
v x y z        # Vertex position
vn x y z       # Vertex normal
f v1 v2 v3     # Face (triangle)
f v1/vt1/vn1 v2/vt2/vn2 v3/vt3/vn3  # Face with texture/normal indices
```

Example:
```
# Cube
v 0 0 0
v 1 0 0
v 1 1 0
v 0 1 0
f 1 2 3
f 1 3 4
```

## Three.js OBJExporter

Three.js provides `OBJExporter` in examples:

```javascript
import { OBJExporter } from 'three/examples/jsm/exporters/OBJExporter.js';

const exporter = new OBJExporter();
const objString = exporter.parse(object3D);

// Write to file (Node.js)
import fs from 'fs';
fs.writeFileSync('output.obj', objString);
```

## Exporting with World Transforms

To export geometry in world coordinates:

```javascript
// Update world matrices first
root.updateMatrixWorld(true);

// Clone and transform geometry
const worldGeometry = mesh.geometry.clone();
worldGeometry.applyMatrix4(mesh.matrixWorld);

// Create new mesh for export
const exportMesh = new THREE.Mesh(worldGeometry);
const objData = exporter.parse(exportMesh);
```

## Merging Multiple Geometries

```javascript
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

const geometries = [];
root.traverse((obj) => {
  if (obj instanceof THREE.Mesh) {
    const geom = obj.geometry.clone();
    geom.applyMatrix4(obj.matrixWorld);
    geometries.push(geom);
  }
});

const merged = mergeGeometries(geometries);
const mergedMesh = new THREE.Mesh(merged);
const objData = exporter.parse(mergedMesh);
```

## Node.js ES Module Setup

For running Three.js in Node.js:

```json
// package.json
{ "type": "module" }
```

```javascript
// script.js
import * as THREE from 'three';
import { OBJExporter } from 'three/examples/jsm/exporters/OBJExporter.js';
```
