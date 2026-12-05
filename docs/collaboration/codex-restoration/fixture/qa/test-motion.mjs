import assert from 'node:assert/strict';
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import vm from 'node:vm';
import { geometryAt } from '../src/geometry.mjs';
const checks = [];
function check(id, fn) { fn(); checks.push({ id, status: 'pass' }); }
const original = readFileSync(new URL('./original-index.html', import.meta.url), 'utf8');
const current = readFileSync(new URL('../src/index.html', import.meta.url), 'utf8');
function page(html, modular = false) {
  const attrs = { circle: {}, square: {} };
  const context = { window: {}, geometryAt, document: { getElementById: id => ({ setAttribute: (k,v) => { attrs[id][k] = v; } }) } };
  vm.createContext(context);
  let code = html.match(/<script(?: type="module")?>([\s\S]*?)<\/script>/)[1];
  if (modular) code = code.replace("import { geometryAt } from './geometry.mjs';", '');
  vm.runInContext(code, context);
  return { ...context, attrs };
}
const baseline = page(original), built = page(current, true);
const snapshots = [];
check('M01-key-times', () => {
  const expected = [[80,180,690,180],[320,180,690,180],[320,180,480,180],[480,180,320,180]];
  [0,2,4,6].forEach((t,i) => {
    const actual = geometryAt(t);
    Object.values(actual).forEach((v,j) => assert.ok(Math.abs(v-expected[i][j]) < 1e-10));
    snapshots.push({ t, ...actual });
  });
});
check('M02-original-equivalence-and-dom-wiring', () => {
  for (let i=0;i<=360;i++) {
    const t=i/60;
    baseline.window.render(t); built.window.render(t);
    assert.deepEqual(built.attrs, baseline.attrs);
    const g=geometryAt(t);
    assert.equal(built.attrs.circle.cx, String(g.cx));
    assert.equal(built.attrs.circle.cy, String(g.cy));
    assert.equal(built.attrs.square.x, String(g.sx-30));
    assert.equal(built.attrs.square.y, String(g.sy-30));
  }
});
check('M03-repeated-reversed-times', () => {
  const times=[0,2,4,6,1,3,5,4.25,5.75];
  const expected=times.map(t=>geometryAt(t));
  for (let pass=0;pass<3;pass++) for (let i=times.length-1;i>=0;i--) {
    assert.deepEqual(geometryAt(times[i]),expected[i]);
    baseline.window.render(times[i]); built.window.render(times[i]);
    assert.deepEqual(built.attrs,baseline.attrs);
  }
  const changed=geometryAt(5); changed.cx=-999;
  assert.equal(geometryAt(5).cx,400);
});
check('M04-clamp-invalid-input', () => {
  assert.deepEqual(geometryAt(-10),geometryAt(0));
  assert.deepEqual(geometryAt(10),geometryAt(6));
  for (const t of [NaN,Infinity,-Infinity,'2',null,undefined]) assert.throws(()=>geometryAt(t),TypeError);
});
check('M05-scene-and-contract-preserved', () => {
  assert.equal(current.split('<script')[0],original.split('<script')[0]);
  for (const key of ['DUR','FPS','SIZE','READY']) assert.equal(JSON.stringify(built.window[key]),JSON.stringify(baseline.window[key]));
  assert.equal(built.window.DUR,6); assert.equal(built.window.FPS,15);
  assert.ok(current.includes("import { geometryAt } from './geometry.mjs';"));
});
check('M06-continuity-at-phase-boundaries', () => {
  for (const t of [2,4]) for (const delta of [-1e-5,1e-5]) {
    const a=geometryAt(t), b=geometryAt(t+delta);
    for (const k of Object.keys(a)) assert.ok(Math.abs(a[k]-b[k])<1e-7);
  }
  assert.ok(geometryAt(5).cy<180 && geometryAt(5).sy>180);
});
const result={status:'pass',command:'node qa/test-motion.mjs',runtime:process.version,checks,keyframes:snapshots,equivalence_samples:361,limitations:['Node VM DOM stub checks only; browser module loading and pixel appearance not inspected.','No video rendered; audio and media acceptance outside this refactor.']};
for (const path of ['src/index.html','src/geometry.mjs','qa/original-index.html','qa/test-motion.mjs']) assert.ok(existsSync(path));
writeFileSync('qa/motion-tests.json',JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify(result,null,2));
