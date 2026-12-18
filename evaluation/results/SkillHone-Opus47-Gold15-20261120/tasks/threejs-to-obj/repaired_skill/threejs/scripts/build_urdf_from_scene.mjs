// Build a minimal URDF (links + joints + mesh references) from a Three.js scene.
//
// Usage:
//   node build_urdf_from_scene.mjs --input <scene_js> --output <file.urdf> --mesh-dir <dir>
//        [--robot-name <name>] [--joint-map <file.json>] [--joint-default <fixed|revolute|prismatic>]
//        [--name-hints] [--include-root] [--mesh-ext obj] [--no-origin] [--absolute-mesh-paths]
//
// Guarantees:
// - Exactly one root link. When several links have no parent within the emitted
//   set (common when parts hang directly off an excluded root), a synthetic
//   root link is emitted and every such link is jointed to it, so the tree is
//   connected and parseable.
// - Each non-root joint carries an <origin xyz> place from the child link's
//   position relative to its parent (so relative placement is preserved).
// - Deterministic (sorted) link and joint order.

import fs from 'fs';
import path from 'path';
import * as THREE from 'three';
import { pathToFileURL } from 'url';

const args = process.argv.slice(2);
const getArg = (flag, fallback = null) => {
    const idx = args.indexOf(flag);
    if (idx === -1 || idx + 1 >= args.length) return fallback;
    return args[idx + 1];
};

const input = getArg('--input');
const output = getArg('--output');
const meshDir = getArg('--mesh-dir');
const robotName = getArg('--robot-name', 'object');
const jointMapPath = getArg('--joint-map');
const jointDefault = getArg('--joint-default', 'fixed');
const useNameHints = args.includes('--name-hints');
const includeRoot = args.includes('--include-root');
const meshExt = getArg('--mesh-ext', 'obj');
const emitOrigin = !args.includes('--no-origin');
const absoluteMeshPaths = args.includes('--absolute-mesh-paths');

if (!input || !output || !meshDir) {
    console.error(
        'Usage: node build_urdf_from_scene.mjs --input <file.js> --output <file.urdf> ' +
        '--mesh-dir <dir> [--robot-name <name>] [--joint-map <file.json>] ' +
        '[--joint-default <fixed|revolute|prismatic>] [--name-hints] [--include-root] ' +
        '[--mesh-ext obj] [--no-origin] [--absolute-mesh-paths]'
    );
    process.exit(2);
}

const normalizeJointType = (value) => {
    const lower = String(value || '').toLowerCase();
    if (lower === 'revolute' || lower === 'prismatic' || lower === 'fixed') {
        return lower;
    }
    return 'fixed';
};

const jointDefaultType = normalizeJointType(jointDefault);

let jointMap = null;
if (jointMapPath) {
    try {
        const raw = fs.readFileSync(jointMapPath, 'utf8');
        jointMap = JSON.parse(raw);
    } catch (error) {
        console.error(`Failed to read joint map ${jointMapPath}: ${error.message}`);
        process.exit(2);
    }
}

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

if (!linkNames.length) {
    console.error('No named groups found; cannot build a URDF.');
    process.exit(1);
}

const inferJointType = (name) => {
    if (jointMap && typeof jointMap[name] === 'string') {
        return normalizeJointType(jointMap[name]);
    }
    if (useNameHints) {
        const lower = name.toLowerCase();
        if (/(slide|rail|linear|track|slider|prismatic)/.test(lower)) {
            return 'prismatic';
        }
        if (/(hinge|rotate|spin|wheel|pivot|revolute)/.test(lower)) {
            return 'revolute';
        }
    }
    return jointDefaultType;
};

const findParentLink = (obj) => {
    let current = obj.parent;
    while (current) {
        if (current.isGroup && current.name && linkNameSet.has(current.name)) {
            return current.name;
        }
        current = current.parent;
    }
    return null;
};

// Position of `child` expressed in the coordinate frame of `parent`.
const relativePosition = (parentName, childObj) => {
    childObj.updateMatrixWorld(true);
    const parentObj = linkMap.get(parentName);
    const pos = new THREE.Vector3().setFromMatrixPosition(childObj.matrixWorld);
    if (!parentObj) {
        // Synthetic root sits at the origin; child position is already relative.
        return pos;
    }
    parentObj.updateMatrixWorld(true);
    const inv = new THREE.Matrix4().copy(parentObj.matrixWorld).invert();
    pos.applyMatrix4(inv);
    return pos;
};

const joints = [];
for (const name of linkNames) {
    const linkObj = linkMap.get(name);
    const parent = findParentLink(linkObj);
    joints.push({ name: `joint_${name}`, parent, child: name, type: inferJointType(name), linkObj });
}

// Ensure exactly one root link: links whose parent is null get a synthetic root.
const roots = joints.filter((j) => j.parent === null);
let baseLinkName = null;
if (roots.length === 1) {
    baseLinkName = roots[0].child;
    // It is the root of the tree; drop its joint.
    const idx = joints.indexOf(roots[0]);
    joints.splice(idx, 1);
} else if (roots.length > 1) {
    baseLinkName = 'base_link';
    let candidate = baseLinkName;
    let suffix = 1;
    while (linkNameSet.has(candidate)) {
        candidate = `base_link_${suffix++}`;
    }
    baseLinkName = candidate;
    for (const r of roots) {
        r.parent = baseLinkName;
    }
}

const allLinkNames = [...linkNames];
if (roots.length > 1) allLinkNames.push(baseLinkName);
const sortedLinkNames = allLinkNames.sort();

const escapeXml = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

const fmt = (n) => {
    const v = Math.abs(n) < 1e-9 ? 0 : n;
    return Number(v.toFixed(6)).toString();
};

const meshPathFor = (name) => {
    const joined = absoluteMeshPaths ? path.resolve(meshDir, `${name}.${meshExt}`) : `${meshDir}/${name}.${meshExt}`;
    return escapeXml(joined);
};

const lines = [];
lines.push('<?xml version="1.0"?>');
lines.push(`<robot name="${escapeXml(robotName)}">`);
// A synthetic root has no corresponding scene group, so emit it without a
// visual (its mesh would not exist). Real links reference their OBJ.
const syntheticRoot = roots.length > 1 ? baseLinkName : null;
for (const name of sortedLinkNames) {
    lines.push(`  <link name="${escapeXml(name)}">`);
    if (name !== syntheticRoot) {
        lines.push('    <visual>');
        lines.push('      <geometry>');
        lines.push(`        <mesh filename="${meshPathFor(name)}" />`);
        lines.push('      </geometry>');
        lines.push('    </visual>');
    }
    lines.push('  </link>');
}
for (const joint of joints.sort((a, b) => a.name.localeCompare(b.name))) {
    lines.push(`  <joint name="${escapeXml(joint.name)}" type="${joint.type}">`);
    lines.push(`    <parent link="${escapeXml(joint.parent)}"/>`);
    lines.push(`    <child link="${escapeXml(joint.child)}"/>`);
    if (emitOrigin && joint.linkObj) {
        const pos = relativePosition(joint.parent, joint.linkObj);
        lines.push(`    <origin xyz="${fmt(pos.x)} ${fmt(pos.y)} ${fmt(pos.z)}" rpy="0 0 0" />`);
    }
    lines.push('  </joint>');
}
lines.push('</robot>');

fs.mkdirSync(path.dirname(path.resolve(output)), { recursive: true });
fs.writeFileSync(output, lines.join('\n'));
console.log(`Wrote ${output} (${sortedLinkNames.length} links, ${joints.length} joints, root="${baseLinkName}")`);
