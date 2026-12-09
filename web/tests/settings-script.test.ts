// Script `set` against the settings registry: canonical paths, old paths with a warning that names the new one, values checked, unknown paths.
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import { settingsRegistry } from '../src/settings/registry';

const opts = { settings: settingsRegistry };
const cues = (text: string) => compileScript(text, opts).score?.cues.filter((c) => c.kind === 'param') ?? [];

describe('script set and the settings registry', () => {
  it('takes a canonical path and gives the player the params path', () => {
    const r = compileScript('set view.sightlines.alphaMin to 0.3 over 2 seconds', opts);
    expect(r.errors).toEqual([]);
    expect(cues('set view.sightlines.alphaMin to 0.3')[0]).toMatchObject({ path: 'sightlines.alphaMin', to: 0.3 });
  });
  it('takes an old path, with a warning and a fix that names the new one', () => {
    const r = compileScript('set sightlines.alphaMin to 0.3', opts);
    expect(r.score).not.toBeNull();
    expect(r.errors).toHaveLength(1);
    expect(r.errors[0]).toMatchObject({ severity: 'warning', code: 'set.old-path', suggestions: ['view.sightlines.alphaMin'] });
    expect(r.errors[0]!.fix!.edits[0]).toMatchObject({ line: 1, col: 5, end: 24, text: 'view.sightlines.alphaMin' });
    expect(cues('set sightlines.alphaMin to 0.3')[0]).toMatchObject({ path: 'sightlines.alphaMin' });
    expect(cues('set xray to off')[0]).toMatchObject({ path: 'xray', to: false });
    expect(cues('set post.ao to on')[0]).toMatchObject({ path: 'post.ao' });
  });
  it('an unknown path is an error with did you mean from the registry', () => {
    const r = compileScript('set view.sightlines.alfaMin to 0.3', opts);
    expect(r.score).toBeNull();
    expect(r.errors[0]).toMatchObject({ severity: 'error', hint: expect.stringContaining('view.sightlines.alphaMin') });
  });
  it('a group name is an error that lists settings in it', () => {
    const r = compileScript('set view.sightlines to 1', opts);
    expect(r.errors[0]).toMatchObject({ severity: 'error', message: expect.stringMatching(/group/) });
  });
  it('a setting a film cannot change is refused, and a value is checked', () => {
    expect(compileScript('set view.xray.pinFloor to 0.5', opts).errors[0]).toMatchObject({ severity: 'error', message: expect.stringMatching(/film cannot change/) });
    expect(compileScript('set ui.pointerMode to arrow', opts).errors[0]).toMatchObject({ severity: 'error' });
    const bad = compileScript('set view.sightlines.alphaMin to 4', opts);
    expect(bad.errors[0]).toMatchObject({ severity: 'error', message: expect.stringMatching(/at most 1/) });
    expect(compileScript('set view.tiers.farMode to hiden', opts).errors[0]!.message).toMatch(/Did you mean "hidden"/);
    expect(compileScript('set view.tiers.farMode to hidden', opts).errors).toEqual([]);
    expect(compileScript('set view.sightlines.alphaMin to on', opts).errors[0]).toMatchObject({ severity: 'error' });
  });
  it('without the registry the old check is unchanged', () => {
    expect(compileScript('set a.b to 1', { paramPaths: ['a.b'] }).errors).toEqual([]);
  });
});
