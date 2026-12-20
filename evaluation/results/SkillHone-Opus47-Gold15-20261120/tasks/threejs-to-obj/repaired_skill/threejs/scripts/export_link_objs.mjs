// Per-link (per-named-group) OBJ exporter.
//
// Usage:
//   node export_link_objs.mjs --input <scene_js> --out-dir <dir> [--include-root] [--axis none|zup|-zup]
//
// Each named THREE.Group becomes a link. Meshes are assigned to their nearest
// named ancestor group; a link's export never descends into a child link.
//
// Coverage rule: any mesh whose nearest named ancestor is the root (or that has
// no named ancestor at all) is NOT abandoned. With --include-root (or when the
// root itself is unnamed and holds meshes) such meshes are written to a
// dedicated `<root>.obj` / `_root.obj` link so no geometry is silently lost.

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
const outDir = getArg('--out-dir');
const includeRoot = args.includes('--include-root');
const axis = getArg('--axis', 'none');

if (!input || !outDir) {
    console.error('Usage: node export_link_objs.mjs --input <scene_js> --out-dir <dir> [--include-root] [--axis none|zup|-zup]');
    process.exit(2);
}

if (!['none', 'zup', '-zup'].includes(axis)) {
    console.error(`Unknown --axis "${axis}" (expected none, zup, or -zup)`);
    process.exit(2);
}

const axisMatrix = new THREE.Matrix4();
if (axis === 'zup') axisMatrix.makeRotationX(Math.PI / 2);
else if (axis === '-zup') axisMatrix.makeRotationX(-Math.PI / 2);

fs.mkdirSync(outDir, { recursive: true });

const sceneModuleURL = pathToFileURL(path.resolve(input)).href;
const sceneModule = await import(sceneModuleURL);
const root = sceneModule.createScene();
root.updateMatrixWorld(true);

const linkMap = new Map();
root.traverse((obj) => {
    if (!obj.isGroup || !obj.name) return;
    if (!includeRoot && obj === root) return;
    linkMap.set(obj.name, obj);
});

const linkNames = Array.from(linkMap.keys()).sort();
const linkNameSet = new Set(linkNames);

const addGeometry = (geometries, geometry, matrix) => {
    if (!geometry) return;
    let geom = geometry.clone();
    geom.applyMatrix4(matrix);
    if (axis !== 'none') geom.applyMatrix4(axisMatrix);
    if (geom.index) geom = geom.toNonIndexed();
    if (!geom.attributes.normal) {
        geom.computeVertexNormals();
    }
    // Keep only position + normal so heterogeneous meshes merge cleanly.
    for (const name of Object.keys(geom.attributes)) {
        if (name !== 'position' && name !== 'normal') geom.deleteAttribute(name);
    }
    geometries.push(geom);
};

const collectGeometries = (linkObj) => {
    const geometries = [];
    const tempMatrix = new THREE.Matrix4();
    const instanceMatrix = new THREE.Matrix4();

    const visit = (obj) => {
        if (obj !== linkObj && obj.isGroup && linkNameSet.has(obj.name)) {
            return; // stop at child links
        }
        if (obj.isInstancedMesh) {
            const count = obj.count ?? obj.instanceCount ?? 0;
            for (let i = 0; i < count; i += 1) {
                obj.getMatrixAt(i, instanceMatrix);
                tempMatrix.copy(obj.matrixWorld).multiply(instanceMatrix);
                addGeometry(geometries, obj.geometry, tempMatrix);
            }
        } else if (obj.isMesh) {
            addGeometry(geometries, obj.geometry, obj.matrixWorld);
        }
        for (const child of obj.children) {
            visit(child);
        }
    };

    visit(linkObj);
    return geometries;
};

// Find the owning link of a mesh (nearest named ancestor in export scope).
const ownerLinkName = (mesh) => {
    let current = mesh.parent;
    while (current) {
        if (current.isGroup && current.name && linkNameSet.has(current.name)) {
            return current.name;
        }
        current = current.parent;
    }
    return null;
};

const exported = [];
const exporter = new OBJExporter();

const writeLink = (name, linkObj) => {
    const geometries = collectGeometries(linkObj);
    if (!geometries.length) return false;
    const merged = mergeGeometries(geometries, false);
    if (!merged) {
        console.error(`Failed to merge geometries for link "${name}".`);
        return false;
    }
    const mesh = new THREE.Mesh(merged);
    mesh.name = name;
    mesh.updateMatrixWorld(true);
    fs.writeFileSync(path.join(outDir, `${name}.obj`), exporter.parse(mesh));
    exported.push(name);
    return true;
};

for (const name of linkNames) {
    writeLink(name, linkMap.get(name));
}

// Orphan meshes: nearest named ancestor is outside the export scope (e.g. the
// excluded root). Group them under a synthetic link so nothing is lost.
const orphanGeometries = [];
const gatherOrphans = (obj) => {
    if (obj !== root && obj.isGroup && obj.name && linkNameSet.has(obj.name)) return;
    if (obj.isInstancedMesh) {
        const tempMatrix = new THREE.Matrix4();
        const instanceMatrix = new THREE.Matrix4();
        const count = obj.count ?? obj.instanceCount ?? 0;
        for (let i = 0; i < count; i += 1) {
            obj.getMatrixAt(i, instanceMatrix);
            tempMatrix.copy(obj.matrixWorld).multiply(instanceMatrix);
            addGeometry(orphanGeometries, obj.geometry, tempMatrix);
        }
    } else if (obj.isMesh && ownerLinkName(obj) === null) {
        addGeometry(orphanGeometries, obj.geometry, obj.matrixWorld);
    }
    for (const child of obj.children) gatherOrphans(child);
};

if (!includeRoot) gatherOrphans(root);

if (orphanGeometries.length) {
    const merged = mergeGeometries(orphanGeometries, false);
    if (merged) {
        // Avoid overwriting an already-exported link with the same name.
        let orphanName = (root.name || 'root');
        if (exported.includes(orphanName)) orphanName = `${orphanName}_orphans`;
        while (exported.includes(orphanName)) orphanName = `${orphanName}_`;
        const mesh = new THREE.Mesh(merged);
        mesh.name = orphanName;
        mesh.updateMatrixWorld(true);
        fs.writeFileSync(path.join(outDir, `${orphanName}.obj`), exporter.parse(mesh));
        exported.push(orphanName);
        console.warn(
            `Note: ${orphanGeometries.length} geometry group(s) sat directly under the ` +
            `excluded root and were written to "${orphanName}.obj". Pass --include-root to ` +
            `keep them attached to the root link instead.`
        );
    }
}

console.log(`Wrote ${exported.length} link OBJ files to ${outDir}: ${exported.join(', ')}`);
