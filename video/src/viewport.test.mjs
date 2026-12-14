import test from "node:test";
import assert from "node:assert/strict";
import {cameraView, withCamera, coverPlacement, steadyPush, betweenViews} from "./viewport.mjs";

test("steady push can continue a composed view without resetting to full frame", () => {
  const a = cameraView(1080,1920,500,1000,3.6);
  const b = cameraView(1080,1920,500,1000,5.8);
  assert.deepEqual(steadyPush(b,0,a),a);
  assert.deepEqual(steadyPush(b,1,a),b);
  assert.deepEqual(steadyPush(b,.5,a),betweenViews(a,b,.5));
  for (let i=0;i<=78;i++) {
    const v = steadyPush(b,i/78,a);
    assert.ok(Math.abs(v.dx + 500*v.zoom - 540)<1e-8);
    assert.ok(Math.abs(v.dy + 1000*v.zoom - 960)<1e-8);
  }
  assert.throws(() => steadyPush(b,Infinity,a),RangeError);
});

test("diagonal track has logarithmic scale and a reversible straight path", () => {
  const a = {zoom: 1.4, dx: -250, dy: -180};
  const b = {zoom: 3.2, dx: -40, dy: -960};
  assert.deepEqual(betweenViews(a,b,-1), a);
  assert.deepEqual(betweenViews(a,b,2), b);
  assert.ok(Math.abs(betweenViews(a,b,.5).zoom - Math.sqrt(1.4*3.2)) < 1e-9);
  for(let i=0;i<=120;i++) {
    const v=betweenViews(a,b,i/120), r=betweenViews(b,a,1-i/120);
    assert.ok(Math.abs((v.dx-a.dx)/(b.dx-a.dx)-(v.dy-a.dy)/(b.dy-a.dy))<1e-9);
    assert.ok(Math.abs(v.dx-r.dx)+Math.abs(v.dy-r.dy)+Math.abs(v.zoom-r.zoom)<1e-9);
  }
});
test("constant magnification pan, inset views and invalid inputs", () => {
  const a = {zoom:.92,dx:10,dy:20};
  assert.deepEqual(betweenViews(a,{...a,dx:50},.5),{...a,dx:30});
  for(const zoom of [0,-1,NaN,Infinity]) assert.throws(()=>betweenViews(a,{...a,zoom},.5),RangeError);
  assert.throws(()=>betweenViews(a,a,NaN),RangeError);
});

test("overview is pixel-aligned regardless of focus and anchor", () => {
  assert.deepEqual(cameraView(1920, 1080, 1650, 90, 1, 0.4, 0.6), {zoom: 1, dx: 0, dy: 0});
});

test("one matrix scales all scene coordinates about the tracked point", () => {
  const view = cameraView(1080, 1920, 700, 980, 12, 0.5, 0.6);
  assert.equal(700 * view.zoom + view.dx, 540);
  assert.equal(980 * view.zoom + view.dy, 1152);
  const calls = [];
  const ctx = {
    save: () => calls.push("save"),
    transform: (...matrix) => calls.push(matrix),
    restore: () => calls.push("restore"),
  };
  assert.throws(() => withCamera(ctx, view, () => {throw Error("draw aborted");}), /draw aborted/);
  assert.deepEqual(calls, ["save", [12, 0, 0, 12, view.dx, view.dy], "restore"]);
});

test("the visible rectangle stays within the source on both axes", () => {
  for (const [w,h] of [[1920,1080],[1080,1920]]) {
    for (const z of [1, 1.5, 12]) {
      for (const x of [-10, 0, w/2, w, w+10]) {
        for (const y of [-10, 0, h/2, h, h+10]) {
          const {dx,dy} = cameraView(w,h,x,y,z);
          assert.ok(dx <= 0 && dy <= 0 && dx + w*z >= w && dy + h*z >= h);
        }
      }
    }
  }
});

test("invalid camera inputs are rejected", () => {
  for (const args of [[0,1,0,0,1], [1,1,0,NaN,2], [10,10,5,5,0.1]]) {
    assert.throws(() => cameraView(...args), RangeError);
  }
});

test("landscape crop trims top and bottom without distorting the image", () => {
  const box = coverPlacement(1600, 900, 800, 600, 0.5, 0.25);
  assert.deepEqual([box.left, box.top, box.drawWidth, box.drawHeight],
    [0, -75, 1600, 1200]);
  assert.deepEqual(box.project(400, 300), {x: 800, y: 525});
});

test("portrait crop and camera agree on a shared landmark", () => {
  const box = coverPlacement(900, 1600, 2400, 1600, 0.2);
  const {x, y} = box.project(800, 900);
  assert.deepEqual([x, y], [500, 900]);
  const {dx, dy, zoom} = cameraView(900, 1600, x, y, 5);
  assert.deepEqual([x * zoom + dx, y * zoom + dy], [450, 800]);
});

test("invalid photo sizes or crop alignments are rejected", () => {
  for (const args of [[0, 1, 1, 1], [1, 1, 0, 1], [1, 1, 1, 1, -1], [1, 1, 1, 1, 1, NaN]]) {
    assert.throws(() => coverPlacement(...args), RangeError);
  }
});

test("locked pushes stay in bounds, move in one direction and stop exactly", () => {
  for (const [w, h] of [[1920, 1080], [1080, 1920]]) {
    const end = cameraView(w, h, w * 0.6, h * 0.48, 4.2, 0.5, 0.6);
    let prev = steadyPush(end, -1);
    assert.deepEqual(prev, {zoom: 1, dx: 0, dy: 0});
    for (let frame = 1; frame <= 120; frame++) {
      const view = steadyPush(end, frame / 120);
      assert.ok(view.zoom >= prev.zoom && view.zoom <= end.zoom);
      for (const axis of ["dx", "dy"]) {
        assert.ok(view[axis] <= prev[axis]);
        const fraction = (view.zoom - 1) / (end.zoom - 1);
        assert.ok(Math.abs(view[axis] - end[axis] * fraction) < 1e-9);
      }
      assert.ok(view.dx + w * view.zoom >= w && view.dy + h * view.zoom >= h);
      prev = view;
    }
    assert.deepEqual(prev, end);
    assert.deepEqual(steadyPush(end, 2), end);
  }
});

test("a 1x push stays fixed and invalid progress is rejected", () => {
  const identity = {zoom: 1, dx: 0, dy: 0};
  assert.deepEqual(steadyPush(identity, 0.7), identity);
  assert.throws(() => steadyPush(identity, NaN), RangeError);
  assert.throws(() => steadyPush({...identity, zoom: 0.8}, 0.5), RangeError);
});
