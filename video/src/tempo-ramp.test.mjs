import test from 'node:test';
import assert from 'node:assert/strict';
import {tempoRamp} from './tempo-ramp.mjs';

test('cue times invert animation phase to well within one audio sample', () => {
  for (const [a,b] of [[2,12],[12,2],[3,3],[3,3.000001]]) {
    const ramp = tempoRamp(10,14,a,b);
    for (let i=0; i<=240; i++) {
      const t = 10+i/60;
      assert.ok(Math.abs(ramp.timeAt(ramp.beatAt(t))-t) < 1/48000);
    }
    assert.equal(ramp.beatAt(8),0);
    assert.equal(ramp.timeAt(999),14);
    assert.equal(ramp.timeAt(-1),10);
  }
});

test('beat spacing shrinks during acceleration, invalid tempos fail', () => {
  const {timeAt,beats} = tempoRamp(0,4,2,12);
  assert.ok(Math.abs(beats-40/Math.log(6)) < 1e-10);
  assert.ok(timeAt(2)-timeAt(1) < timeAt(1));
  for(const p of [[0,0,1,2],[0,1,0,2],[0,2,2,Infinity]]) {
    assert.throws(()=>tempoRamp(...p),RangeError);
  }
});
