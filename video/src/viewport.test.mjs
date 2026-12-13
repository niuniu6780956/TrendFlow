import test from "node:test";
import assert from "node:assert/strict";
import {cameraView, withCamera, coverPlacement} from "./viewport.mjs";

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
