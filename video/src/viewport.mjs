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
 * Push from the full frame to one locked view. Use the same progress for
 * scale and pan so a fixed point follows a straight path without overshoot.
 * Logarithmic zoom distributes magnification over the length of the move.
 */
export function steadyPush(end, progress, start = null) {
  // A composed start preserves the current framing across a cut.
  if (start !== null) {
    const t = Math.max(0, Math.min(1, progress));
    if (!Number.isFinite(progress)) throw new RangeError("Expected finite progress");
    return betweenViews(start, end, t ** 3 * (10 + t * (-15 + 6 * t)));
  }
  const {zoom, dx, dy} = end;
  if (![zoom, dx, dy, progress].every(Number.isFinite) || zoom < 1) {
    throw new RangeError("Expected a finite view and progress, with zoom >= 1");
  }
  if (progress <= 0 || zoom === 1) return {zoom: 1, dx: 0, dy: 0};
  if (progress >= 1) return {zoom, dx, dy};
  const t = progress;
  const ease = t ** 3 * (10 + t * (-15 + 6 * t));
  const scale = Math.pow(zoom, ease);
  const fraction = (scale - 1) / (zoom - 1);
  return {zoom: scale, dx: dx * fraction, dy: dy * fraction};
}

/**
 * Blend two composed camera positions. Use a common interpolation weight
 * for pan and scale to keep a stationary landmark on a straight line.
 * Supply eased progress to choose timing independently of the path.
 */
export function betweenViews(from, to, progress) {
  if (![from, to].every(v => v && v.zoom > 0 &&
      [v.zoom, v.dx, v.dy].every(Number.isFinite)) || !Number.isFinite(progress)) {
    throw new RangeError("Expected finite camera positions with positive scale and finite progress");
  }
  if (progress <= 0) return {...from};
  if (progress >= 1) return {...to};
  const ratio = Math.log(to.zoom) - Math.log(from.zoom);
  const weight = Math.abs(ratio) < 1e-8 ? progress :
    (Math.exp((1 - progress) * Math.log(from.zoom) + progress * Math.log(to.zoom)) - from.zoom) /
    (to.zoom - from.zoom);
  const blend = (a, b) => a * (1 - weight) + b * weight;
  return {zoom: blend(from.zoom, to.zoom), dx: blend(from.dx, to.dx), dy: blend(from.dy, to.dy)};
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

/**
 * Place a photo without stretching it. Alignments in [0,1] control which
 * part of the overflow is trimmed, as with object-fit: cover. Map landmarks
 * with the same scale and offsets before applying the camera transform.
 */
export function coverPlacement(width, height, sourceWidth, sourceHeight,
  alignX = 0.5, alignY = 0.5) {
  if (![width, height, sourceWidth, sourceHeight].every(n => Number.isFinite(n) && n > 0)
      || ![alignX, alignY].every(n => Number.isFinite(n) && n >= 0 && n <= 1)) {
    throw new RangeError("Expected positive image dimensions and alignment in [0,1]");
  }
  const scale = Math.max(width / sourceWidth, height / sourceHeight);
  const drawWidth = sourceWidth * scale;
  const drawHeight = sourceHeight * scale;
  const left = (width - drawWidth) * alignX;
  const top = (height - drawHeight) * alignY;
  return {
    left, top, drawWidth, drawHeight,
    project(x, y) {
      return {x: left + x * scale, y: top + y * scale};
    },
  };
}
