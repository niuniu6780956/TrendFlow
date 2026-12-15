/**
 * Screen-space throw into an upright receiver, positive y down.
 * The x component brakes smoothly above the rim. y is ballistic with
 * one constant acceleration from release, through the apex, to rest.
 * This is a pure path: querying it backwards retraces the same points.
 */
export function dropArc(from, to, apexY, alignY) {
  const [x0, y0] = from, [x1, y1] = to;
  if (![x0,y0,x1,y1,apexY,alignY].every(Number.isFinite)
      || apexY >= Math.min(y0,y1) || alignY < apexY || alignY > y1) {
    throw new RangeError("Expected a peak above the endpoints and a valid descent height");
  }
  const up = Math.sqrt(y0 - apexY);
  const span = up + Math.sqrt(y1 - apexY);
  const apex = up / span;
  const aligned = (up + Math.sqrt(alignY - apexY)) / span;
  function point(progress) {
    const t = Math.min(1, Math.max(0, progress));
    const f = Math.min(1, t / aligned);
    const x = f === 1 ? x1 : x1 + (x0 - x1) * (1 - f) ** 2;
    const y = t === 0 ? y0 : t === 1 ? y1 : apexY + (span * t - up) ** 2;
    return [x, y];
  }
  return {apex, aligned, point};
}
