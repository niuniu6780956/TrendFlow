// Pure geometry extracted unchanged from the approved six-second fixture.
const clamp = x => Math.max(0, Math.min(1, x));
const ease = x => { const u = clamp(x); return u*u*u*(10 + u*(-15 + 6*u)); };
const mix = (a,b,u) => a + (b-a)*u;
export function geometryAt(t) {
  if (typeof t !== 'number' || !Number.isFinite(t)) {
    throw new TypeError('render(t) requires a finite number of seconds');
  }
  const time = Math.max(0, Math.min(6, t));
  let cx = mix(80, 320, ease(time / 2));
  let cy = 180;
  let sx = mix(690, 480, ease((time - 2) / 2));
  let sy = 180;
  if (time >= 4) {
    const u = ease((time - 4) / 2);
    const arc = 65 * Math.sin(Math.PI * u);
    cx = mix(320, 480, u);
    sx = mix(480, 320, u);
    cy = 180 - arc;
    sy = 180 + arc;
  }
  return { cx, cy, sx, sy };
}
