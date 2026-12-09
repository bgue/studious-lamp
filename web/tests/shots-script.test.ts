// The `camera` statement and `fly to shot`: the cues they compile to (src/anim/script/ext/shots).
import { describe, expect, it } from 'vitest';
import { compileOn } from './scriptk-helpers';

const cue = (text: string) => {
  const r = compileOn('fzk', text);
  return { errors: r.errors.filter((d) => d.severity === 'error'), cues: r.score?.cues ?? [] };
};

describe('camera statement', () => {
  it('turns by any subset of the angles, in any order', () => {
    const { errors, cues } = cue('camera elevation 30 azimuth 45 distance 20 m roll 5 lens 50 mm over 3 s');
    expect(errors).toEqual([]);
    const c = cues[0] as unknown as { kind: string; dur: number; to: { angles: Record<string, number> } };
    expect(c.kind).toBe('camera');
    expect(c.dur).toBe(3);
    expect(c.to.angles).toMatchObject({ azimuth: 45, elevation: 30, distance: 20, roll: 5 });
    expect(c.to.angles.fov).toBeCloseTo(2 * Math.atan(12 / 50) * (180 / Math.PI), 6);
  });
  it('names a view, with an optional fit', () => {
    const c = cue('camera iso ne fit model').cues[0] as unknown as { to: { angles: Record<string, unknown> } };
    expect(c.to.angles).toEqual({ named: 'iso ne', fit: 'model' });
  });
  it('gives one cue for fly to shot', () => {
    const { errors, cues } = cue('fly to shot "Entrance" over 2 s');
    expect(errors).toEqual([]);
    expect(cues[0]).toMatchObject({ kind: 'camera', to: { view: 'Entrance' } });
  });
});
