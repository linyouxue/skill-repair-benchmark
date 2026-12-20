// Whole-scene OBJ exporter with InstancedMesh expansion.
//
// Usage:
//   node export_instanced_obj.mjs --input <scene_js> --output <file.obj> [--axis none|zup|-zup]
//
// - Bakes each mesh's world matrix into a cloned geometry (InstancedMesh: one
//   clone per instance), merges them, and writes a single OBJ.
// - --axis zup  applies a +90 degrees X rotation (standard Y-up -> Blender Z-up).
// - --axis -zup applies a -90 degrees X rotation (only if the task asks for it).
// - Always writes geometry onto a fresh, identity-transform wrapper mesh so
//   OBJExporter does not apply the transform a second time.

import fs from 'fs';
import path from 'path';
import * as THREE from 'three';
import { OBJExporter } from 'three/examples/jsm/exporters/OBJExporter.js';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { pathToFileURL } from 'url';

const args = process.argv.slice(2);
const getArg = (flag, fallback = null) => {
    const idx = args.indexOf(flag);
    if (idx === -1 || idx + 1 >= args.length) return fallback;
    return args[idx + 1];
};

const input = getArg('--input');
const output = getArg('--output');
const axis = getArg('--axis', 'none');

if (!input || !output) {
    console.error('Usage: node export_instanced_obj.mjs --input <scene_js> --output <file.obj> [--axis none|zup|-zup]');
    process.exit(2);
}

if (!['none', 'zup', '-zup'].includes(axis)) {
    console.error(`Unknown --axis "${axis}" (expected none, zup, or -zup)`);
    process.exit(2);
}

const axisMatrix = new THREE.Matrix4();
if (axis === 'zup') axisMatrix.makeRotationX(Math.PI / 2);
else if (axis === '-zup') axisMatrix.makeRotationX(-Math.PI / 2);

const sceneModuleURL = pathToFileURL(path.resolve(input)).href;
const sceneModule = await import(sceneModuleURL);
const root = sceneModule.createScene();
root.updateMatrixWorld(true);

const geometries = [];
const tempMatrix = new THREE.Matrix4();
const instanceMatrix = new THREE.Matrix4();

const addGeometry = (source, matrix) => {
    if (!source) return;
    let geom = source.clone();
    geom.applyMatrix4(matrix);
    if (axis !== 'none') geom.applyMatrix4(axisMatrix);
    if (geom.index) geom = geom.toNonIndexed();
    if (!geom.attributes.normal) geom.computeVertexNormals();
    // Keep only position + normal so heterogeneous meshes can merge cleanly.
    for (const name of Object.keys(geom.attributes)) {
        if (name !== 'position' && name !== 'normal') geom.deleteAttribute(name);
    }
    geometries.push(geom);
};

root.traverse((obj) => {
    if (obj.isInstancedMesh) {
        const count = obj.count ?? obj.instanceCount ?? 0;
        for (let i = 0; i < count; i += 1) {
            obj.getMatrixAt(i, instanceMatrix);
            tempMatrix.copy(obj.matrixWorld).multiply(instanceMatrix);
            addGeometry(obj.geometry, tempMatrix);
        }
        return;
    }
    if (obj.isMesh && obj.geometry) {
        addGeometry(obj.geometry, obj.matrixWorld);
    }
});

if (!geometries.length) {
    console.error('No meshes found in the scene; nothing to export.');
    process.exit(1);
}

const mergedGeometry = mergeGeometries(geometries, false);
if (!mergedGeometry) {
    console.error('mergeGeometries returned null (incompatible attributes). Export failed.');
    process.exit(1);
}

mergedGeometry.computeBoundingBox();
const bbox = mergedGeometry.boundingBox;
console.log(
    `Bounding box (after axis=${axis}): ` +
    `x[${bbox.min.x.toFixed(4)}, ${bbox.max.x.toFixed(4)}] ` +
    `y[${bbox.min.y.toFixed(4)}, ${bbox.max.y.toFixed(4)}] ` +
    `z[${bbox.min.z.toFixed(4)}, ${bbox.max.z.toFixed(4)}]`
);

const mergedMesh = new THREE.Mesh(mergedGeometry);
mergedMesh.name = (root.name || 'scene');
mergedMesh.updateMatrixWorld(true);

const exporter = new OBJExporter();
const objText = exporter.parse(mergedMesh);

fs.mkdirSync(path.dirname(path.resolve(output)), { recursive: true });
fs.writeFileSync(output, objText);
console.log(`Wrote ${output} (${objText.length} bytes, ${geometries.length} geometries)`);
