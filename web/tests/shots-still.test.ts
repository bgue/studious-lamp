// The pure parts of a still (src/shots/still.ts): size, spec, file names and the matte of a transparent background.
import { describe, expect, it } from 'vitest';
import { matte, stillFileName, stillSize, stillSpec, uniqueStillNames } from '../src/shots/still';

const win = { width: 800, height: 600 };

describe('stillSize', () => {
  it('takes the window times the scale when no side is given', () => {
    expect(stillSize({}, win)).toEqual({ width: 800, height: 600 });
    expect(stillSize({ scale: 2 }, win)).toEqual({ width: 1600, height: 1200 });
  });
  it('keeps the aspect of the window when one side is given, and the exact size when both are', () => {
    expect(stillSize({ width: 400 }, win)).toEqual({ width: 400, height: 300 });
    expect(stillSize({ height: 1080 }, win)).toEqual({ width: 1440, height: 1080 });
    expect(stillSize({ width: 1921, height: 1081 }, win)).toEqual({ width: 1921, height: 1081 });
  });
  it('scales down to the limit of the card, keeping the aspect', () => {
    expect(stillSize({ width: 8000, height: 4000 }, win, 4000)).toEqual({ width: 4000, height: 2000 });
  });
});

describe('stillSpec', () => {
  const shot = { output: { width: 1000, height: 500, format: 'jpg' as const, background: '#112233', hud: true }, caption: { title: 'T', subtitle: 'S' } };
  it('puts the request over the output of the shot over the defaults', () => {
    expect(stillSpec(shot, {}, win)).toMatchObject({ width: 1000, height: 500, format: 'jpg', background: '#112233', transparent: false, caption: { title: 'T', subtitle: 'S' } });
    expect(stillSpec(shot, { width: 300, height: 200, format: 'png', hud: false }, win)).toMatchObject({ width: 300, height: 200, format: 'png', caption: null });
    expect(stillSpec(null, {}, win)).toMatchObject({ width: 800, height: 600, format: 'png', background: null, caption: null });
  });
  it('a transparent background needs a png and ignores the colour', () => {
    expect(stillSpec(shot, { transparent: true }, win)).toMatchObject({ transparent: false, background: null });
    expect(stillSpec(shot, { transparent: true, format: 'png' }, win)).toMatchObject({ transparent: true, background: null });
  });
  it('draws a caption of the request when the hud is on', () => {
    expect(stillSpec(null, { hud: true, caption: { title: 'X' } }, win).caption).toEqual({ title: 'X' });
    expect(stillSpec(null, { hud: true }, win).caption).toBeNull();
  });
});

describe('file names', () => {
  it('repairs a name that cannot be a file name and numbers repeats', () => {
    expect(stillFileName('Plant room', 'png')).toBe('Plant room.png');
    expect(stillFileName('a/b: c', 'jpg')).toBe('a-b- c.jpg');
    expect(stillFileName('  ', 'png')).toBe('still.png');
    expect(uniqueStillNames(['A', 'a', 'B', 'A'], 'png')).toEqual(['A.png', 'a-2.png', 'B.png', 'A-3.png']);
  });
});

describe('matte', () => {
  it('recovers colour and alpha from a draw over black and one over white', () => {
    // pixel 0: opaque red; 1: empty; 2: half transparent white (over black 128, over white 255)
    const black = new Uint8ClampedArray([255, 0, 0, 255, 0, 0, 0, 255, 128, 128, 128, 255]);
    const white = new Uint8ClampedArray([255, 0, 0, 255, 255, 255, 255, 255, 255, 255, 255, 255]);
    const m = matte(black, white);
    expect([...m.slice(0, 4)]).toEqual([255, 0, 0, 255]);
    expect(m[7]).toBe(0);
    expect(m[11]).toBeCloseTo(128, -1);
    expect(m[8]).toBeGreaterThan(240);
  });
});

describe('export picture with a size and a format', () => {
  it('the sidecars keep the output options and name the file by its format', async () => {
    const { collectSidecars, pictureFileName } = await import('../src/anim/record/sidecars');
    const cues = [{ kind: 'op', at: 1, dur: 0, op: 'film.picture', export: true, params: { name: 'plan', width: 3000, height: 2000, format: 'jpg', hud: true } }] as never;
    const p = collectSidecars(cues).pictures[0]!;
    expect(p).toMatchObject({ name: 'plan', hud: true, out: { width: 3000, height: 2000, format: 'jpg' } });
    expect(pictureFileName('plan', 'jpg')).toBe('plan.jpg');
    expect(collectSidecars([{ kind: 'op', at: 0, dur: 0, op: 'picture', export: true, params: { name: 'x' } }] as never).pictures[0]!.out).toBeUndefined();
  });
});
