/**
 * Compute a uniform camera transform in desktop pixels. At 1x the source
 * and viewport coincide. At the edges, stop panning before revealing blank
 * pixels, even if that means the tracked point moves away from its anchor.
 */
export function cameraView(width, height, x, y, zoom, anchorX = 0.5, anchorY = 0.5) {
  if (![width, height, x, y, zoom, anchorX, anchorY].every(Number.isFinite)
      || width <= 0 || height <= 0 || zoom < 1) {
    throw new RangeError("Expected a positive viewport, finite coordinates and zoom >= 1");
  }
  const pan = (extent, point, anchor) =>
    Math.min(0, Math.max(extent * (1 - zoom), extent * anchor - point * zoom));
  return {zoom, dx: pan(width, x, anchorX), dy: pan(height, y, anchorY)};
}

/**
 * Draw background and foreground in one coordinate space. A nested canvas
 * transform (for example device pixel ratio) is preserved across calls.
 */
export function withCamera(ctx, view, draw) {
  ctx.save();
  try {
    ctx.transform(view.zoom, 0, 0, view.zoom, view.dx, view.dy);
    draw(ctx);
  } finally {
    ctx.restore();
  }
}
