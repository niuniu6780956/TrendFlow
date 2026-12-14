/** An exponential tempo ramp, with an analytic inverse for sample-accurate cues.
 * Rates are in beats/second. The transport stops at both boundaries. */
export function tempoRamp(start, end, from, to) {
  if (![start, end, from, to].every(Number.isFinite) || end <= start || from <= 0 || to <= 0) {
    throw new RangeError('Expected a positive interval and beat rates');
  }
  const length = end - start;
  const k = Math.log(to / from) / length;
  function beatAt(seconds) {
    const t = Math.max(0, Math.min(length, seconds - start));
    return from * (k === 0 ? t : Math.expm1(k * t) / k);
  }
  const beats = beatAt(end);
  function timeAt(beat) {
    if (beat <= 0) return start;
    if (beat >= beats) return end;
    return start + (k === 0 ? beat / from : Math.log1p(k * beat / from) / k);
  }
  return {beatAt, timeAt, beats};
}
