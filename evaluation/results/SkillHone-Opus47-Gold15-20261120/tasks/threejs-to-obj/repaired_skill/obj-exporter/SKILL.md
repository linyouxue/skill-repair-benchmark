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

`OBJExporter.parse(object)` **traverses** the passed object and, for every
mesh/line/points child, applies that child's `matrixWorld` to its vertices and
normals. It writes `o <mesh.name>` for each child, so an unnamed mesh yields an
empty `o ` line. Give the exported mesh(es) a name if you rely on OBJ object
groups.

## Exporting with World Transforms

`OBJExporter` already bakes each child's `matrixWorld`, so you usually do **not**
need to pre-bake. Pre-baking is only needed when you want to *flatten* many
meshes into one, or when you must modify geometry (e.g. join/partition) before
export.

**Double-transform hazard.** If you bake `matrixWorld` into a geometry and then
leave that geometry on a mesh that still carries the original transform, the
exporter applies the transform a second time:

```javascript
// WRONG: geometry baked, but wrapper mesh keeps position (10,0,0)
const g = mesh.geometry.clone();
g.applyMatrix4(mesh.matrixWorld);   // vertices already near x=10
const bad = new THREE.Mesh(g);
bad.position.copy(mesh.position);   // exporter adds another +10 -> x~20
```

Always put pre-baked geometry on a wrapper with an **identity** transform
(fresh `new THREE.Mesh(geom)` with no `position`/`rotation`/`scale`, or a group
you never move), then call `updateMatrixWorld(true)` once before parsing:

```javascript
// Update world matrices first
root.updateMatrixWorld(true);

// Clone and transform geometry
const worldGeometry = mesh.geometry.clone();
worldGeometry.applyMatrix4(mesh.matrixWorld);

// Fresh mesh => identity matrixWorld => exporter adds nothing more
const exportMesh = new THREE.Mesh(worldGeometry);
exportMesh.name = mesh.name || 'mesh';
exportMesh.updateMatrixWorld(true);
const objData = exporter.parse(exportMesh);
```

## Axis conversion (Y-up to Z-up)

Three.js is **Y-up**; Blender is **Z-up**. The standard conversion for a Y-up
model is the mapping `(x, y, z) -> (x, -z, y)`, which is a **+90° (not -90°)
rotation about X**:

```javascript
const toZUp = new THREE.Matrix4().makeRotationX(Math.PI / 2); // +90° X
// verify: (0,1,0)->(0,0,1) up, (0,0,1)->(0,-1,0), (1,2,3)->(1,-3,2)
```

A **-90° X** rotation (`makeRotationX(-Math.PI / 2)`) maps `(0,1,0)->(0,0,-1)`,
i.e. it points the up axis **down**. It only gives a correct Z-up result if the
source model was authored Z-up (or if the instruction defines its own sign
convention). The two are easy to confuse, so **decide from the task wording, then
verify numerically** rather than assuming. Do not silently assume "-90°" means
"Y-up to Z-up".

### Verifying orientation before trusting the file

Do not eyeball a single vertex. Check the whole object's extent. Two ways:

```javascript
geom.computeBoundingBox(); // after baking the axis matrix
// A floor-resting Y-up model (base at y=0) must keep z>=0 in Z-up:
// if bbox.min.z is strongly negative and bbox.max.z ~ 0, up is inverted.
```

Or use the reusable checker, which compares the written OBJ's Z range against
the source Y range (the only unambiguous test, since a model resting on z=0
looks the same either way when you only glance at a sign):

```bash
# script: skills/threejs/scripts/check_obj_orientation.mjs
node <skills>/threejs/scripts/check_obj_orientation.mjs --obj out.obj \
  --expect up-plus-z --src-min-y <minY> --src-max-y <maxY>
# exit 0 OK, 1 mismatch, 3 inconclusive (--src-* missing)
```

Compute `<minY>/<maxY>` from the scene before rotating, e.g. with
`new THREE.Box3().setFromObject(root)`. Assert the mapping you intend
(source +Y extent -> +Z extent for standard Z-up) before writing the file.

## Merging Multiple Geometries

`mergeGeometries` returns **`null`** (and logs a warning) when inputs disagree,
and **throws** on an empty array. Guard both, and normalize attributes first:

```javascript
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

const geometries = [];
root.updateMatrixWorld(true);
root.traverse((obj) => {
  if (!obj.isMesh || !obj.geometry) return;
  let geom = obj.geometry.clone();
  geom.applyMatrix4(obj.matrixWorld);
  if (geom.index) geom = geom.toNonIndexed(); // all-or-nothing indexing
  if (!geom.attributes.normal) geom.computeVertexNormals();
  geometries.push(geom);
});

if (geometries.length === 0) throw new Error('No meshes to export');

const merged = mergeGeometries(geometries, false);
if (!merged) {
  // mixed vertex attributes (uv/color/etc.) across meshes
  throw new Error('mergeGeometries returned null — normalize attributes first');
}
const mergedMesh = new THREE.Mesh(merged);
const objData = exporter.parse(mergedMesh);
```

Every geometry must share the same attribute set and the same indexed/non-indexed
state. De-indexing all of them (as above) and, when needed, keeping only
`position`/`normal` avoids silent `null` merges. For `InstancedMesh`, expand
each instance (see the `threejs` skill) before merging.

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

Import the scene module via `pathToFileURL(absPath).href` (dynamic `import`),
and `fs.mkdirSync(outDir, { recursive: true })` before writing, so a missing
output directory never becomes an `EACCES`/`ENOENT` failure.
