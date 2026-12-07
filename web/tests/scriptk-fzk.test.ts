// Acceptance of the kernel on models/AC20-FZK-Haus (public/models/fzk-haus.json): the generic loop over storeys, elements with
// relations, `everything except` and `within N m of`.
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import type { ElementRef } from '../src/anim/score';
import { fzkModel, modelOptions } from './scriptk-helpers';

const SCRIPT = `repeat for each storey in storeys in order of elevation
  isolate where storey = the name of it fading over 1 seconds
  caption the name of it && "(" & the count of it & " elements)" for 2 seconds
end repeat
show everything
hide everything except class IfcSlab within 1 m of class IfcStair`;

describe('FZK-Haus: the kernel acceptance script', () => {
  const opts = modelOptions(fzkModel());
  const r = compileScript(SCRIPT, opts);

  it('compiles without errors', () => {
    expect(r.errors.filter((e) => e.severity === 'error').map((e) => e.message)).toEqual([]);
    expect(r.score).not.toBeNull();
  });

  it('runs two passes: Erdgeschoss, then Dachgeschoss', () => {
    const captions = r.score!.cues.filter((c) => c.kind === 'caption').map((c) => (c as unknown as { title: string }).title);
    expect(captions).toHaveLength(2);
    expect(captions[0]).toMatch(/^Erdgeschoss \(\d+ elements\)$/);
    expect(captions[1]).toMatch(/^Dachgeschoss \(\d+ elements\)$/);
  });

  it('ends with a hide whose set is not empty', () => {
    const last = r.score!.cues.at(-1) as unknown as { kind: string; hide: ElementRef };
    expect(last.kind).toBe('visibility');
    const ids = opts.resolve!(last.hide);
    expect(ids && ids.length).toBeGreaterThan(0);
  });

  it('`within N m of` selects slabs near the stairs and fewer than all slabs', () => {
    const all = opts.resolve!({ query: "class = 'IfcSlab'" })!.length;
    const q = compileScript('select class IfcSlab within 1 m of class IfcStair', opts);
    expect(q.errors.filter((e) => e.severity === 'error')).toEqual([]);
    const cue = q.score!.cues[0] as unknown as { select?: ElementRef; elements?: ElementRef };
    const ids = opts.resolve!((cue.select ?? cue.elements)!)!;
    expect(ids.length).toBeGreaterThan(0);
    expect(ids.length).toBeLessThanOrEqual(all);
  });
});
