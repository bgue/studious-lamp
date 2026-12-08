// The look options of the 4D film that change while it plays: inactive work (desaturate), temporary works (off, on, see-through), the
// style fields and their defaults, the set of inactive elements, the runner that applies them, the script statements, the CLI flags.
import { describe, expect, it } from 'vitest';
import { buildDemoPlan } from '../src/anim/fourd/demoPlan';
import type { DemoModel } from '../src/anim/fourd/demoPlan';
import { DEFAULT_TEMP_OPACITY, clampPercent, filmLookOf, inactiveLevel, inactiveSet, isInactiveState } from '../src/anim/fourd/filmLook';
import { Schedule4dRunner } from '../src/anim/fourd/runner';
import type { LookSink } from '../src/anim/fourd/runner';
import { S_ACTIVE, S_AHEAD, S_BEHIND, S_COMPLETE, S_EXISTING, S_FUTURE, S_REMOVED } from '../src/anim/fourd/timeline';
import { DEFAULT_STYLE } from '../src/schedule/types';
import { emptyConfig, parseConfig, setStyle } from '../src/map4d/scheduleConfig';
import { compileScript } from '../src/anim/script/compiler';
import { DOCS_PLANS } from './director-helpers';

describe('the style fields', () => {
  it('default to no desaturation, temporary works on, 40 percent when see-through; existing films do not change', () => {
    expect(DEFAULT_STYLE.desaturateInactive).toBeUndefined();
    expect(DEFAULT_STYLE.temporaryWorks).toBeUndefined();
    expect(filmLookOf(DEFAULT_STYLE)).toEqual({ inactive: 0, temp: 'on', tempOpacity: DEFAULT_TEMP_OPACITY });
    expect(DEFAULT_TEMP_OPACITY).toBe(40);
  });

  it('are read from the style and clamped', () => {
    expect(filmLookOf({ desaturateInactive: 70, temporaryWorks: 'alpha', temporaryWorksOpacity: 25 })).toEqual({ inactive: 70, temp: 'alpha', tempOpacity: 25 });
    expect(filmLookOf({ desaturateInactive: 250, temporaryWorksOpacity: -3 })).toMatchObject({ inactive: 100, tempOpacity: 0 });
    expect(filmLookOf({ temporaryWorks: 'bogus' as never }).temp).toBe('on');
    expect(clampPercent(Number.NaN)).toBe(0);
    expect(inactiveLevel(70)).toBeCloseTo(0.3, 6);
    expect(inactiveLevel(0)).toBe(1);
  });

  it('a configuration file with them round-trips, and a wrong value is dropped with a message', () => {
    const c = setStyle(emptyConfig(), { desaturateInactive: 60, temporaryWorks: 'alpha', temporaryWorksOpacity: 30 });
    const back = parseConfig(JSON.stringify(c));
    expect(back.problems).toEqual([]);
    expect(back.config!.style).toMatchObject({ desaturateInactive: 60, temporaryWorks: 'alpha', temporaryWorksOpacity: 30 });
    const bad = parseConfig(JSON.stringify({ ...emptyConfig(), style: { ...DEFAULT_STYLE, desaturateInactive: 400, temporaryWorks: 'glass', temporaryWorksOpacity: 'x' } }));
    expect(bad.problems.join(' ')).toContain('style.desaturateInactive');
    expect(bad.problems.join(' ')).toContain('style.temporaryWorks is not off, on or alpha');
    expect(bad.problems.join(' ')).toContain('style.temporaryWorksOpacity');
    expect(bad.config!.style.desaturateInactive).toBeUndefined();
    expect(bad.config!.style.temporaryWorks).toBeUndefined();
  });

  it('an older configuration without them reads unchanged', () => {
    const r = parseConfig(JSON.stringify(emptyConfig()));
    expect(r.problems).toEqual([]);
    expect(r.config!.style.desaturateInactive).toBeUndefined();
    expect(filmLookOf(r.config!.style)).toEqual({ inactive: 0, temp: 'on', tempOpacity: 40 });
  });
});

describe('which elements are inactive', () => {
  it('built, existing and not-yet-active elements are, while other work is active; active and removed ones are not', () => {
    for (const c of [S_COMPLETE, S_AHEAD, S_EXISTING, S_FUTURE]) expect(isInactiveState(c, true)).toBe(true);
    for (const c of [S_ACTIVE, S_BEHIND, S_REMOVED]) expect(isInactiveState(c, true)).toBe(false);
  });

  it('nothing is inactive when nothing is active', () => {
    for (const c of [S_COMPLETE, S_AHEAD, S_EXISTING, S_FUTURE]) expect(isInactiveState(c, false)).toBe(false);
    const none = inactiveSet([S_COMPLETE, S_COMPLETE, S_FUTURE], 3);
    expect(none.active).toBe(0);
    expect(none.inactive).toBe(0);
  });

  it('flags the set for a mix of states', () => {
    const codes = [S_ACTIVE, S_COMPLETE, S_FUTURE, S_BEHIND, S_AHEAD, S_REMOVED, S_EXISTING];
    const s = inactiveSet(codes, codes.length);
    expect(s.active).toBe(2);
    expect([...s.flags]).toEqual([0, 1, 1, 0, 1, 0, 1]);
    expect(s.inactive).toBe(4);
  });
});

// ---------------------------------------------------------------- the runner

const classes = ['IfcSlab', 'IfcWall', 'IfcColumn', 'IfcDuctSegment', 'IfcCovering', 'IfcWindow'];
const model: DemoModel = {
  name: 'T',
  storeys: [{ id: 0, name: 'L1', elevation: 0 }, { id: 1, name: 'L2', elevation: 3 }, { id: 2, name: 'L3', elevation: 6 }],
  elements: Array.from({ length: 90 }, (_, i) => ({ globalId: `e${i}`, ifcClass: classes[i % classes.length]!, storey: i % 3, bounds: [i, 0, 0, i + 1, 1, 1] })),
};
const plan = buildDemoPlan(model);

class Sink implements LookSink {
  levels = new Map<number, number>();
  setHidden(): void {}
  setAlpha(): void {}
  setTint(): void {}
  setGlow(): void {}
  setFocus(): void {}
  commit(): void {}
  reset(): void {}
  setInactive(id: number, level: number): void {
    if (level >= 0.999) this.levels.delete(id);
    else this.levels.set(id, level);
  }
}

const mk = (sink: Sink, style: Partial<typeof plan.style> = {}, tempWorks?: ConstructorParameters<typeof Schedule4dRunner>[0]['tempWorks']): Schedule4dRunner =>
  new Schedule4dRunner({ plan: { ...plan, style: { ...plan.style, ...style } }, ids: plan.elements.map((_, i) => i), sink, cueDur: 10, ...(tempWorks ? { tempWorks } : {}) });

describe('the runner and inactive work', () => {
  it('does nothing at 0 percent (the default): existing films do not change', () => {
    const sink = new Sink();
    const r = mk(sink);
    for (const p of [0.2, 0.5, 0.8]) r.update(p);
    expect(sink.levels.size).toBe(0);
  });

  it('greys the built work while other work is active and leaves the active work alone', () => {
    const sink = new Sink();
    const r = mk(sink, { desaturateInactive: 70 });
    let checked = false;
    for (const p of [0.3, 0.45, 0.6]) {
      r.update(p);
      const active = new Set(r.idsIn('active'));
      const done = r.idsIn('completed');
      if (active.size === 0 || done.length === 0) continue;
      checked = true;
      for (const id of active) expect(sink.levels.has(id)).toBe(false);
      for (const id of done) expect(sink.levels.get(id)).toBeCloseTo(0.3, 6);
    }
    expect(checked).toBe(true);
  });

  it('follows the slider live, without a restart: more, less, off', () => {
    const sink = new Sink();
    const r = mk(sink, { desaturateInactive: 30 });
    r.update(0.5);
    const done = r.idsIn('completed');
    expect(done.length).toBeGreaterThan(0);
    expect(sink.levels.get(done[0]!)).toBeCloseTo(0.7, 6);
    r.setInactive(90);
    r.update(0.5);
    expect(sink.levels.get(done[0]!)).toBeCloseTo(0.1, 6);
    r.setInactive(0);
    r.update(0.5);
    expect(sink.levels.size).toBe(0);
  });

  it('nothing is inactive once the last work is done, and it comes back when seeking back', () => {
    const sink = new Sink();
    const r = mk(sink, { desaturateInactive: 70 });
    r.update(0.5);
    expect(sink.levels.size).toBeGreaterThan(0);
    r.update(1);
    expect(r.idsIn('active').length).toBe(0);
    expect(sink.levels.size).toBe(0);
    r.update(0.5);
    expect(sink.levels.size).toBeGreaterThan(0);
  });

  it('a script cue (setInactive) and the style meet in one value', () => {
    const r = mk(new Sink(), { desaturateInactive: 20 });
    expect(r.look.inactive).toBe(20);
    r.setInactive(55.4);
    expect(r.look.inactive).toBe(55);
    r.setInactive(500);
    expect(r.look.inactive).toBe(100);
  });
});

describe('the runner and temporary works', () => {
  it('starts the layer with the look of the style, and changes it on demand', () => {
    const calls: Array<[string, number]> = [];
    const target = { update: () => undefined, reset: () => undefined, setLook: (m: string, o: number) => void calls.push([m, o]) };
    const r = mk(new Sink(), { temporaryWorks: 'alpha', temporaryWorksOpacity: 25 }, target);
    r.update(0.1);
    expect(calls[0]).toEqual(['alpha', 25]);
    r.setTempWorks('off');
    expect(calls[1]).toEqual(['off', 25]);
    r.setTempWorks('alpha', 60);
    expect(calls[2]).toEqual(['alpha', 60]);
    r.setTempWorks('on');
    expect(calls[3]).toEqual(['on', 60]);
  });
});

// ---------------------------------------------------------------- script statements (compiler golden cases)

describe('the script statements', () => {
  const cues = (src: string): unknown[] => {
    const r = compileScript(src, { plans: DOCS_PLANS });
    expect(r.errors).toEqual([]);
    return r.score!.cues.map(({ line: _l, ...c }) => c);
  };
  const error = (src: string): string => compileScript(src, { plans: DOCS_PLANS }).errors[0]?.message ?? '';

  it('inactive desaturate N percent, inactive off', () => {
    expect(cues('inactive desaturate 70 percent')).toEqual([{ kind: 'inactive', at: 0, dur: 0, percent: 70 }]);
    expect(cues('inactive desaturate 70')).toEqual([{ kind: 'inactive', at: 0, dur: 0, percent: 70 }]);
    expect(cues('inactive off')).toEqual([{ kind: 'inactive', at: 0, dur: 0, percent: 0 }]);
  });

  it('temporary works off | on | see-through [N percent]', () => {
    expect(cues('temporary works off')).toEqual([{ kind: 'tempWorks', at: 0, dur: 0, mode: 'off' }]);
    expect(cues('temporary works on')).toEqual([{ kind: 'tempWorks', at: 0, dur: 0, mode: 'on' }]);
    expect(cues('temporary works see-through 40 percent')).toEqual([{ kind: 'tempWorks', at: 0, dur: 0, mode: 'alpha', opacity: 40 }]);
    expect(cues('temporary works see-through')).toEqual([{ kind: 'tempWorks', at: 0, dur: 0, mode: 'alpha' }]);
  });

  it('they take no time and sit in a timeline', () => {
    const c = cues('wait 5 seconds\ninactive desaturate 50 percent\nwait 5 seconds\ntemporary works off') as Array<{ kind: string; at: number }>;
    expect(c.filter((x) => x.kind === 'inactive' || x.kind === 'tempWorks').map((x) => [x.kind, x.at])).toEqual([['inactive', 5], ['tempWorks', 10]]);
  });

  it('say what is wrong', () => {
    expect(error('inactive desaturate 150 percent')).toContain('percent from 0 to 100');
    expect(error('inactive blur 10')).toContain('Expected');
    expect(error('temporary works glass')).toContain('see-through');
    expect(error('temporary works see-through 140 percent')).toContain('percent from 0 to 100');
    expect(error('temporary scaffold')).toContain('works');
    expect(error('inactive desaturate 70 percent now')).toContain('did not expect');
  });
});
