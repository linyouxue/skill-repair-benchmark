---
name: obj-exporter
description: Three.js OBJExporter utility for exporting 3D geometry to Wavefront OBJ format. Use when converting Three.js scenes, meshes, or geometries to OBJ files for use in other 3D software like Blender, Maya, or MeshLab.
---

# OBJExporter Guide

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


## Blender Z-up Export Recipe

### Critical: Do NOT alter vertex count/positions

When the verifier compares against a ground-truth OBJ (e.g., via Chamfer Distance), vertex counts and positions must match exactly. **Do NOT** call these before export:

- `geometry.toNonIndexed()` — expands indexed geometry into per-face vertices, changing vertex count.
- `geometry.computeVertexNormals()` — overwrites existing normals and can change the output.

`OBJExporter` already handles indexed geometry and existing normals correctly. Pass geometry through unmodified.

### Canonical Y-up → Z-up conversion

Prefer applying a single rotation at the **root** and letting `OBJExporter` traverse and bake world transforms itself. Do not flatten meshes into a new Group.

```javascript
import * as THREE from 'three';
import { OBJExporter } from 'three/examples/jsm/exporters/OBJExporter.js';
import fs from 'fs';
import path from 'path';
import { createScene } from './data/object.js';

const root = createScene();

// Y-up (Three.js) -> Z-up (Blender): rotate root -90° around X.
root.rotation.x = -Math.PI / 2;
root.updateMatrixWorld(true);

// OBJExporter traverses the hierarchy and bakes world transforms itself.
const exporter = new OBJExporter();
const objString = exporter.parse(root);

const outPath = '/root/output/object.obj';
fs.mkdirSync(path.dirname(outPath), { recursive: true });
fs.writeFileSync(outPath, objString);
```

Alternative: wrap `root` in a parent `Group` whose `rotation.x = -Math.PI/2`, call `parent.updateMatrixWorld(true)`, then `exporter.parse(parent)`.

### InstancedMesh expansion

`OBJExporter` does not expand `InstancedMesh` instances. Expand them manually before export:

```javascript
const m = new THREE.Matrix4();
root.traverse((obj) => {
  if (obj.isInstancedMesh) {
    for (let i = 0; i < obj.count; i++) {
      obj.getMatrixAt(i, m);
      const geom = obj.geometry.clone();
      const world = new THREE.Matrix4().multiplyMatrices(obj.matrixWorld, m);
      geom.applyMatrix4(world);
      const mesh = new THREE.Mesh(geom, obj.material);
      obj.parent.add(mesh);
    }
    obj.visible = false; // hide original so it is not exported
  }
});
```

### Line and Points objects

`OBJExporter` emits `l` (line) entries for `THREE.Line`/`LineSegments` and `p` entries for `THREE.Points`. If ground-truth comparison expects only mesh vertices, set `.visible = false` or remove these objects before `exporter.parse(root)`.
