import test from "node:test";
import assert from "node:assert/strict";
import {cameraView, withCamera} from "./viewport.mjs";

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
