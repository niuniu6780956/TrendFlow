import test from 'node:test';
import assert from 'node:assert/strict';
import {dropArc} from './drop-arc.mjs';

test('both horizontal directions brake above the aperture and land at the target', () => {
  for (const x of [0, 150, 300]) {
    const arc = dropArc([x, 40], [150, 128], -30, 13);
    assert.deepEqual(arc.point(-1), [x,40]);
    assert.deepEqual(arc.point(1.5), [150,128]);
    assert.ok(Math.abs(arc.point(arc.apex)[1] + 30) < 1e-9);
    assert.ok(Math.abs(arc.point(arc.aligned)[1] - 13) < 1e-9);
    for (let f=arc.aligned; f<1; f+=0.005) assert.equal(arc.point(f)[0],150);
  }
});

test('vertical acceleration is constant, including when horizontal motion stops', () => {
  const arc = dropArc([92,138], [0,93], 0, 21);
  const y = i => arc.point(i/120)[1];
  const d2 = i => y(i-1) - 2*y(i) + y(i+1);
  for (let i=1; i<120; i++) assert.ok(Math.abs(d2(i)-d2(1)) < 1e-9);
  const samples = Array.from({length:61}, (_,i) => arc.point(i/60));
  for (let i=60; i>=0; i--) assert.deepEqual(arc.point(i/60),samples[i]);
});

test('rejects non-finite endpoints and impossible aperture heights', () => {
  for (const [x,peak,rim] of [[NaN,0,1],[1,3,4],[1,0,6],[1,0,-1]]) {
    assert.throws(() => dropArc([x,3],[5,5],peak,rim), RangeError);
  }
});
