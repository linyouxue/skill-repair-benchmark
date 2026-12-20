// Orientation sanity check for an OBJ exported from a Y-up (Three.js) scene.
//
// Usage:
//   node check_obj_orientation.mjs --obj <file.obj> [--expect up-plus-z|up-minus-z|none]
//        [--src-min-y N] [--src-max-y N]
//
// Reads vertex lines and reports the bounding box. With --src-min-y/--src-max-y
// (the source model's Y extent before rotation) and --expect, it asserts the
// up-axis mapping and exits non-zero on mismatch:
//   up-plus-z  : +90 X, (x,y,z)->(x,-z,y), so z range == [srcMinY, srcMaxY]
//   up-minus-z : -90 X, (x,y,z)->(x,z,-y), so z range == [-srcMaxY, -srcMinY]
//   none       : no assertion, just report
//
// Without a source range it falls back to a sign heuristic: for a floor-resting
// Y-up model (base at y=0), up-plus-z yields z>=0 and an inverted -90 export
// yields z<=0.

import fs from 'fs';

const args = process.argv.slice(2);
const getArg = (flag, fallback = null) => {
    let idx = args.indexOf(flag);
    let value;
    if (idx !== -1 && idx + 1 < args.length) {
        value = args[idx + 1];
    } else {
        const pref = args.find((a) => a.startsWith(`${flag}=`));
        if (pref) value = pref.slice(flag.length + 1);
    }
    if (value === undefined) return fallback;
    const n = Number(value);
    return Number.isNaN(n) ? value : n;
};

const objPath = getArg('--obj');
const expect = getArg('--expect', 'none');
const srcMaxY = getArg('--src-max-y', null);
const srcMinY = getArg('--src-min-y', null);

if (!objPath) {
    console.error('Usage: node check_obj_orientation.mjs --obj <file.obj> [--expect up-plus-z|up-minus-z|none] [--src-min-y N] [--src-max-y N]');
    process.exit(2);
}

const tolerance = 1e-4;
const text = fs.readFileSync(objPath, 'utf8');
const min = [Infinity, Infinity, Infinity];
const max = [-Infinity, -Infinity, -Infinity];
let count = 0;
for (const line of text.split('\n')) {
    if (!line.startsWith('v ')) continue;
    const parts = line.trim().split(/\s+/);
    const xyz = [Number(parts[1]), Number(parts[2]), Number(parts[3])];
    if (xyz.some((n) => Number.isNaN(n))) continue;
    for (let i = 0; i < 3; i += 1) {
        if (xyz[i] < min[i]) min[i] = xyz[i];
        if (xyz[i] > max[i]) max[i] = xyz[i];
    }
    count += 1;
}

if (!count) {
    console.error(`No vertices found in ${objPath}`);
    process.exit(1);
}

const f = (n) => n.toFixed(5);
console.log(`vertices: ${count}`);
console.log(`x:[${f(min[0])}, ${f(max[0])}] y:[${f(min[1])}, ${f(max[1])}] z:[${f(min[2])}, ${f(max[2])}]`);

const near = (a, b) => Math.abs(a - b) <= tolerance;
const haveSrc = srcMinY !== null && srcMaxY !== null && typeof srcMinY === 'number' && typeof srcMaxY === 'number';

if (expect === 'none') {
    process.exit(0);
}

if (!haveSrc) {
    // A sign-only heuristic cannot reliably distinguish +90 from -90 when the
    // model rests on the zero plane (both give a z range touching 0). Require
    // the source Y extent for a trustworthy verdict.
    console.error(
        'INCONCLUSIVE: orientation cannot be decided from the bounding box alone. ' +
        'Pass --src-min-y and --src-max-y (the source model Y extent) for an exact check.'
    );
    process.exit(3);
}

let ok = true;
const fail = (msg) => { console.error(`MISMATCH: ${msg}`); ok = false; };

if (expect === 'up-plus-z') {
    if (!near(min[2], srcMinY)) fail(`expected minZ~=${srcMinY}, got ${f(min[2])}`);
    if (!near(max[2], srcMaxY)) fail(`expected maxZ~=${srcMaxY}, got ${f(max[2])}`);
} else if (expect === 'up-minus-z') {
    if (!near(min[2], -srcMaxY)) fail(`expected minZ~=${-srcMaxY}, got ${f(min[2])}`);
    if (!near(max[2], -srcMinY)) fail(`expected maxZ~=${-srcMinY}, got ${f(max[2])}`);
} else {
    console.error(`Unknown --expect "${expect}" (expected up-plus-z, up-minus-z, or none)`);
    process.exit(2);
}

console.log(ok ? 'orientation check: OK' : 'orientation check: FAILED');
process.exit(ok ? 0 : 1);
