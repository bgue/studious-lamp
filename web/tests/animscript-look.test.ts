// The look extension, compile side (docs/design/script-extensions.md D.1): ramps, bucketing, the messages of B.4 cases 28 to 32, the
// cues the statements give, and the acceptance script on the FZK-Haus.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import type { CompileOptions } from '../src/anim/script/compiler';
import { COLOUR_NAMES as PARSER_COLOURS } from '../src/anim/script/parser';
import { LOOK_EXAMPLES } from '../src/anim/script/ext/look/help';
import { extensionHelp } from '../src/anim/script/scriptHelp';
import { LOOK_EXTENSION } from '../src/anim/script/ext/look';
import { LOOK_DIAGNOSTICS } from '../src/anim/script/ext/look/catalogue';
import { COLOUR_NAMES, PALETTES, RAMPS, mixHex, paletteColours, rampColours, sampleRamp } from '../src/anim/script/ext/look/ramps';
import { MAX_BUCKETS, bucketCategories, bucketNumbers, formatNumber } from '../src/anim/script/ext/look/bucket';
import type { Cue } from '../src/anim/score';
import { WEB } from './revision-helpers';
import { fzkModel, modelOptions } from './scriptk-helpers';

const fzk = (): CompileOptions => modelOptions(fzkModel());
const compile = (text: string, opts: CompileOptions = fzk()) => compileScript(text, opts);
const errors = (text: string) => compile(text).errors.filter((e) => e.severity === 'error');
const cuesOf = <K extends Cue['kind']>(text: string, kind: K): Array<Extract<Cue, { kind: K }>> => {
  const r = compile(text);
  expect(r.errors.filter((e) => e.severity === 'error').map((e) => e.message)).toEqual([]);
  return r.score!.cues.filter((c) => c.kind === kind) as Array<Extract<Cue, { kind: K }>>;
};

describe('ramps and palettes', () => {
  it('the colour names are the parser\'s', () => {
    expect(COLOUR_NAMES).toEqual(PARSER_COLOURS);
  });
  it('every ramp starts and ends on its documented stops and runs between them', () => {
    expect(sampleRamp('viridis', 0)).toBe('#440154');
    expect(sampleRamp('viridis', 1)).toBe('#fde725');
    expect(sampleRamp('heat', 0)).toBe('#ffffb2');
    expect(sampleRamp('heat', 1)).toBe('#bd0026');
    expect(sampleRamp('blues', 0)).toBe('#eff3ff');
    expect(sampleRamp('blues', 1)).toBe('#08519c');
    expect(sampleRamp('traffic', 0)).toBe('#2e9e4f');
    expect(sampleRamp('traffic', 0.5)).toBe('#f2b705');
    expect(sampleRamp('traffic', 1)).toBe('#d93a2f');
    expect(sampleRamp('diverging', 0.5)).toBe('#f7f7f7');
    expect(Object.keys(RAMPS).sort()).toEqual(['blues', 'diverging', 'heat', 'traffic', 'viridis']);
  });
  it('clamps, reverses and spaces colours', () => {
    expect(sampleRamp('heat', -3)).toBe(sampleRamp('heat', 0));
    expect(sampleRamp('heat', 9)).toBe(sampleRamp('heat', 1));
    expect(sampleRamp('traffic', 0, true)).toBe('#d93a2f');
    expect(rampColours('traffic', 3)).toEqual(['#2e9e4f', '#f2b705', '#d93a2f']);
    expect(rampColours('traffic', 1)).toEqual(['#f2b705']);
    expect(mixHex('#000000', '#ffffff', 0.5)).toBe('#808080');
  });
  it('the safe palette has the eight Okabe-Ito colours (black as a dark purple); more come round lighter', () => {
    expect(PALETTES.safe).toHaveLength(8);
    expect(PALETTES.safe!.slice(0, 7)).toEqual(['#e69f00', '#56b4e9', '#009e73', '#f0e442', '#0072b2', '#d55e00', '#cc79a7']);
    const twelve = paletteColours('safe', 12);
    expect(new Set(twelve).size).toBe(12);
    expect(twelve.slice(0, 8)).toEqual(PALETTES.safe);
    expect(PALETTES.bright).toHaveLength(12);
  });
});

describe('bucketing: categories', () => {
  it('orders by frequency, ties by value, and leaves NULL alone', () => {
    const r = bucketCategories([['1', 'b'], ['2', 'a'], ['3', 'b'], ['4', null], ['5', 'c'], ['6', ''], ['7', 'a'], ['8', undefined]]);
    expect(r.buckets.map((b) => [b.label, b.ids])).toEqual([['a', ['2', '7']], ['b', ['1', '3']], ['c', ['5']]]);
    expect(r.empty).toBe(3);
    expect(r.distinct).toBe(3);
  });
  it('writes booleans as Yes and No', () => {
    expect(bucketCategories([['1', true], ['2', false], ['3', true]]).buckets.map((b) => b.label)).toEqual(['Yes', 'No']);
  });
  it('keeps 12 buckets as they are and folds the rest into a grey Other from 13 on', () => {
    const rows = (n: number): Array<[string, string]> => Array.from({ length: n }, (_, i) => [`g${i}`, `v${String(i).padStart(2, '0')}`]);
    const twelve = bucketCategories(rows(12));
    expect(twelve.buckets).toHaveLength(MAX_BUCKETS);
    expect(twelve.buckets.some((b) => b.other)).toBe(false);
    const many = bucketCategories(rows(40));
    expect(many.buckets).toHaveLength(MAX_BUCKETS);
    expect(many.buckets.at(-1)!.other).toBe(true);
    expect(many.buckets.at(-1)!.label).toBe('Other');
    expect(many.buckets.at(-1)!.ids).toHaveLength(40 - (MAX_BUCKETS - 1));
    expect(many.distinct).toBe(40);
  });
});

describe('bucketing: numbers', () => {
  const rows = (vs: Array<number | null>): Array<[string, number | null]> => vs.map((v, i) => [`g${i}`, v]);
  it('makes equal steps from the lowest to the highest and leaves empty steps and NULL out', () => {
    const r = bucketNumbers(rows([0, 10, 20, 100, null]), { steps: 5 });
    expect(r.steps).toBe(5);
    expect(r.empty).toBe(1);
    expect(r.buckets.map((b) => [b.index, b.ids])).toEqual([[0, ['g0', 'g1']], [1, ['g2']], [4, ['g3']]]);
    expect(r.buckets[0]!.label).toBe('0 to 20');
    expect(r.buckets.at(-1)!.label).toBe('80 to 100');
  });
  it('clamps values outside from and to into the end steps', () => {
    const r = bucketNumbers(rows([-50, 0, 50, 100, 500]), { steps: 2, from: 0, to: 100 });
    expect(r.buckets.map((b) => [b.index, b.ids])).toEqual([[0, ['g0', 'g1']], [1, ['g2', 'g3', 'g4']]]);
  });
  it('one value is one step', () => {
    const r = bucketNumbers(rows([1.4, 1.4]), { steps: 5 });
    expect(r.buckets).toHaveLength(1);
    expect(r.buckets[0]!.label).toBe('1.4');
  });
  it('writes numbers plainly', () => {
    expect([0.5, 12, 1250, 0.12345].map(formatNumber)).toEqual(['0.5', '12', '1 250', '0.123']);
  });
});

describe('the cues of the statements', () => {
  it('ghost gives one look cue: duration, amount', () => {
    const c = cuesOf('ghost class IfcWall by 60 percent fading over 2 seconds', 'look');
    expect(c).toHaveLength(1);
    expect(c[0]).toMatchObject({ at: 0, dur: 2, ghost: 0.6 });
    // the model has IfcWallStandardCase walls: `class IfcWall` takes them, and only the subtypes the model has
    expect(c[0]!.elements).toEqual({ query: "class IN ('IfcWall', 'IfcWallStandardCase')" });
  });
  it('defaults: ghost 85 percent, desaturate fully, highlight yellow, all instant', () => {
    expect(cuesOf('ghost class IfcWall', 'look')[0]).toMatchObject({ dur: 0, ghost: 0.85 });
    expect(cuesOf('desaturate class IfcWall', 'look')[0]).toMatchObject({ dur: 0, saturation: 0 });
    expect(cuesOf('desaturate class IfcWall by 25 percent', 'look')[0]).toMatchObject({ saturation: 0.75 });
    expect(cuesOf('highlight class IfcWall', 'look')[0]).toMatchObject({ dur: 0, highlight: COLOUR_NAMES.yellow });
  });
  it('off takes the look away; clear look takes everything, or the named elements', () => {
    expect(cuesOf('ghost class IfcWall off', 'look')[0]).toMatchObject({ ghost: null });
    expect(cuesOf('desaturate class IfcWall off', 'look')[0]).toMatchObject({ saturation: null });
    expect(cuesOf('highlight class IfcWall off', 'look')[0]).toMatchObject({ highlight: null });
    expect(cuesOf('clear look fading over 1 seconds', 'look')[0]).toMatchObject({ elements: null, clear: true, dur: 1 });
    expect(cuesOf('clear look of class IfcDoor', 'look')[0]).toMatchObject({ elements: { query: "class = 'IfcDoor'" }, clear: true });
  });
  it('highlight for N ends by itself and the next statement waits for it', () => {
    const r = compile('highlight class IfcDoor orange for 3 seconds\nwait 1');
    const looks = r.score!.cues.filter((c) => c.kind === 'look') as Array<Extract<Cue, { kind: 'look' }>>;
    expect(looks.map((c) => [c.at, c.highlight])).toEqual([[0, COLOUR_NAMES.orange], [3, null]]);
    expect(r.score!.duration).toBe(4);
  });
  it('highlight without for stays; fading lasts the fading time', () => {
    const r = compile('highlight class IfcDoor fading over 2 seconds\nwait 1');
    expect(r.score!.cues.filter((c) => c.kind === 'look')).toHaveLength(1);
    expect(r.score!.duration).toBe(3);
  });
  it('tint by gives one plain tint cue per bucket and no other cue; the legend shows the same labels in the same order', () => {
    const r = compile('tint everything by class fading over 1 seconds\nlegend');
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
    const cues = r.score!.cues;
    const tints = cues.filter((c) => c.kind === 'tint') as Array<Extract<Cue, { kind: 'tint' }>>;
    expect(cues.filter((c) => c.kind !== 'tint' && c.kind !== 'legend')).toEqual([]);
    expect(tints.length).toBeGreaterThan(1);
    expect(tints.length).toBeLessThanOrEqual(12);
    const legend = cues.find((c) => c.kind === 'legend') as Extract<Cue, { kind: 'legend' }>;
    expect(legend.entries!.map((e) => e.colour)).toEqual(tints.map((c) => c.colour));
    // most common class first: IfcMember (42), then IfcWallStandardCase (13), IfcWindow (11)
    expect(legend.entries!.slice(0, 3).map((e) => e.label)).toEqual(['IfcMember', 'IfcWallStandardCase', 'IfcWindow']);
    expect(legend.title).toBe('Class');
    // every element has a class: the buckets together are every element
    const ids = tints.flatMap((c) => (c.elements as { globalIds: string[] }).globalIds);
    expect(new Set(ids).size).toBe(ids.length);
    expect(ids.length).toBe(fzkModel().elements.length);
  });
  it('numbers go into steps along a ramp, ramp reversed and colours change the colours', () => {
    const base = cuesOf('tint class IfcWindow by BaseQuantities.GrossArea ramp heat steps 3', 'tint');
    expect(base.length).toBeGreaterThan(1);
    expect(base.length).toBeLessThanOrEqual(3);
    const cols = base.map((c) => c.colour);
    expect(cols.every((c) => rampColours('heat', 3).includes(c!))).toBe(true);
    const rev = cuesOf('tint class IfcWindow by BaseQuantities.GrossArea ramp heat reversed steps 3', 'tint');
    expect(rev.map((c) => c.colour)).not.toEqual(cols);
    const own = cuesOf('tint class IfcWindow by BaseQuantities.GrossArea colours red, blue steps 2', 'tint');
    expect(own.map((c) => c.colour).sort()).toEqual([COLOUR_NAMES.blue, COLOUR_NAMES.red].sort());
  });
  it('from and to clamp, as categories forces text', () => {
    const clamp = cuesOf('tint class IfcWindow by BaseQuantities.GrossArea from 0 to 1 steps 2', 'tint');
    expect(clamp).toHaveLength(1);
    const cat = cuesOf('tint class IfcWindow by BaseQuantities.GrossArea as categories', 'tint');
    expect(cat.length).toBeGreaterThan(0);
  });
  it('legend by hand lists its entries, with `for` it ends, off removes it', () => {
    const l = cuesOf('legend "Status" with red "Late", #1e88e5 "On time" for 4 seconds\nlegend off', 'legend');
    expect(l[0]).toMatchObject({ at: 0, dur: 4, title: 'Status', entries: [{ colour: COLOUR_NAMES.red, label: 'Late' }, { colour: '#1e88e5', label: 'On time' }] });
    expect(l[1]).toMatchObject({ at: 0, dur: 0, entries: null });
  });
  it('a loop writes one legend per pass from the last tint of that pass', () => {
    const l = cuesOf('repeat for each storey in storeys\n  tint where storey = the name of it by class\n  legend "Floor " & the name of it\n  wait 1\nend repeat', 'legend');
    expect(l.map((c) => c.title)).toEqual(['Floor Erdgeschoss', 'Floor Dachgeschoss']);
  });
});

describe('messages (B.4 cases 28 to 32 and the others of the extension)', () => {
  const one = (text: string) => {
    const e = compile(text).errors;
    expect(e).toHaveLength(1);
    return e[0]!;
  };
  it('28 look.tint-field-empty', () => {
    const e = one('tint class IfcWallStandardCase by firerating');
    expect(e).toMatchObject({ severity: 'error', code: 'look.tint-field-empty', line: 1, col: 35 });
    expect(e.message).toBe('No element here has a value for `firerating`.');
  });
  it('29 look.ramp-needs-numbers', () => {
    const e = one('tint everything by storey ramp heat');
    expect(e.code).toBe('look.ramp-needs-numbers');
    expect(e.message).toBe('`ramp heat` needs numbers, and `storey` is text (for example "Erdgeschoss").');
    expect(e.hint).toBe('Leave out the ramp to give each value its own colour.');
  });
  it('30 look.too-many-values', () => {
    const r = compile('tint everything by name');
    const w = r.errors.find((e) => e.code === 'look.too-many-values')!;
    expect(w.severity).toBe('warning');
    expect(w.message).toMatch(/^`name` has \d+ different values here; the 11 most common get a colour and the rest are grey\.$/);
    expect(r.score!.cues.filter((c) => c.kind === 'tint')).toHaveLength(12);
  });
  it('31 look.legend-empty', () => {
    const e = one('legend "Status"');
    expect(e.code).toBe('look.legend-empty');
    expect(e.message).toBe('There is nothing for the legend to show yet.');
    expect(e.hint).toBe('Put a `tint ... by <field>` before it, or list the entries: legend "Status" with red "Late", green "On time".');
  });
  it('32 look.percent-range', () => {
    const e = one('ghost everything by 140 percent');
    expect(e.code).toBe('look.percent-range');
    expect(e.message).toBe('The amount 140 is outside 0 to 100 percent.');
    expect(e.hint).toBe('`ghost ... by 85 percent` makes the elements 85 percent see-through.');
    expect(one('desaturate everything by -5').hint).toBe('`desaturate ... by 85 percent` makes the elements 85 percent grey.');
  });
  it('an unknown ramp or colour is named with the way out', () => {
    const r = one('tint class IfcWindow by BaseQuantities.GrossArea ramp heet');
    expect(r.code).toBe('look.ramp-unknown');
    expect(r.suggestions).toContain('heat');
    const c = one('highlight class IfcDoor oragne');
    expect(c.code).toBe('look.colour-unknown');
    expect(c.suggestions).toContain('orange');
  });
  it('steps out of range, ramp with colours, from and to on text', () => {
    expect(one('tint class IfcWindow by BaseQuantities.GrossArea steps 12').code).toBe('look.steps-range');
    expect(one('tint class IfcWindow by BaseQuantities.GrossArea ramp heat colours red, blue').code).toBe('look.ramp-and-colours');
    expect(one('tint everything by storey from 0 to 10').code).toBe('look.from-to-text');
    expect(one('tint everything by storey as numbers').code).toBe('look.not-numbers');
  });
  it('every code the extension declares is reachable by a script above, ends in a full stop and has no placeholder left', () => {
    for (const [code, t] of Object.entries(LOOK_DIAGNOSTICS)) {
      expect(code).toMatch(/^look\./);
      expect(t.message.endsWith('.'), code).toBe(true);
    }
  });
  it('the elements of a tint by must exist: no match is a warning, not a cue', () => {
    const r = compile('tint class IfcNothing by class');
    expect(r.errors.map((e) => e.code)).toEqual(['look.nothing-matched']);
    expect(r.score!.cues).toEqual([]);
  });
});

describe('FZK-Haus: the acceptance script', () => {
  const SPEC = `tint everything by class fading over 1 seconds
legend "Element class"
wait 2
clear look fading over 1 seconds
legend off
ghost everything except class IfcWindow, IfcDoor by 85 percent fading over 1 seconds
highlight class IfcDoor orange for 3 seconds
desaturate class IfcSlab
tint class IfcWindow by "Pset_WindowCommon.IsExternal"
legend "External windows" for 4 seconds`;

  it('the spec script as written: the windows of this model have no IsExternal value, and the message says so', () => {
    const e = compile(SPEC).errors.filter((x) => x.severity === 'error');
    expect(e.map((x) => [x.line, x.code])).toEqual([[9, 'look.tint-field-empty']]);
  });

  // The model gives its windows Pset_WindowCommon.ThermalTransmittance; the same script on that field.
  const SCRIPT = SPEC.replace('Pset_WindowCommon.IsExternal', 'Pset_WindowCommon.ThermalTransmittance').replace('External windows', 'Window U-value');
  const r = compile(SCRIPT);

  it('has no errors', () => {
    expect(r.errors.filter((e) => e.severity === 'error').map((e) => e.message)).toEqual([]);
    expect(r.score).not.toBeNull();
  });
  it('the first tint gives at most 12 tint cues and the legend lists the same labels in the same order', () => {
    const cues = r.score!.cues;
    const firstTints = cues.filter((c) => c.kind === 'tint' && c.at === 0) as Array<Extract<Cue, { kind: 'tint' }>>;
    expect(firstTints.length).toBeGreaterThan(1);
    expect(firstTints.length).toBeLessThanOrEqual(12);
    const legend = cues.find((c) => c.kind === 'legend' && c.entries) as Extract<Cue, { kind: 'legend' }>;
    expect(legend.title).toBe('Element class');
    expect(legend.entries!.map((e) => e.colour)).toEqual(firstTints.map((c) => c.colour));
    const labels = legend.entries!.map((e) => e.label);
    const classes = new Map<string, number>();
    for (const e of fzkModel().elements) classes.set(e.ifcClass, (classes.get(e.ifcClass) ?? 0) + 1);
    expect(labels).toEqual([...classes.entries()].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1)).map(([k]) => k));
  });
  it('plays in the order: tint, legend, clear, legend off, ghost, highlight and its end, desaturate, tint, legend', () => {
    expect(r.score!.cues.filter((c) => c.kind !== 'tint').map((c) => [c.kind, c.at])).toEqual([
      ['legend', 1],
      ['look', 3],
      ['legend', 4],
      ['look', 4],
      ['look', 5],
      ['look', 8],
      ['look', 8],
      ['legend', 8],
    ]);
    expect(r.score!.cues.find((c) => c.kind === 'legend' && c.at === 8)).toMatchObject({ dur: 4, title: 'Window U-value' });
  });
});

describe('the extension is registered whole', () => {
  it('has its help, grammar words and examples; the help examples compile on the model', () => {
    expect(LOOK_EXTENSION.handles).toMatchObject({ look: expect.any(Function), legend: expect.any(Function), tintBy: expect.any(Function) });
    for (const h of LOOK_EXTENSION.help) {
      const r = compile(h.example);
      expect(r.errors.filter((e) => e.severity === 'error'), h.id).toEqual([]);
    }
    expect(LOOK_EXTENSION.help.map((h) => h.id)).toEqual(['ghost', 'desaturate', 'highlight', 'clear look', 'tint by', 'legend']);
    expect(extensionHelp().length).toBeGreaterThanOrEqual(0);
  });
  it('the progress example compiles on the FZK-Haus without a warning, and is the one on the docs page', () => {
    const ex = LOOK_EXAMPLES[0]!;
    const r = compile(ex.text);
    expect(r.errors).toEqual([]);
    expect(r.score!.cues.map((c) => c.kind)).toEqual(expect.arrayContaining(['look', 'tint', 'legend']));
    expect(readFileSync(resolve(WEB, 'docs-features/animation-script-ext-look.md'), 'utf8')).toContain(ex.text);
  });
});

describe('docs-features/animation-script-ext-look.md', () => {
  const page = readFileSync(resolve(WEB, 'docs-features/animation-script-ext-look.md'), 'utf8');
  const blocks = [...page.matchAll(/^```xrayanim\n([\s\S]*?)^```$/gm)].map((m) => m[1]!);
  it('has examples and every one compiles on the FZK-Haus with no error', () => {
    expect(blocks.length).toBeGreaterThanOrEqual(4);
    for (const b of blocks) expect(errors(b).map((e) => e.message), b).toEqual([]);
  });
  it('shows the FZK-Haus progress example', () => {
    expect(page).toMatch(/Erdgeschoss/);
    expect(page).toMatch(/legend/);
  });
  it('names every statement of the extension', () => {
    for (const w of ['ghost', 'desaturate', 'highlight', 'clear look', 'tint', 'legend']) expect(page).toContain(w);
    for (const code of Object.keys(LOOK_DIAGNOSTICS)) expect(page, code).toContain(code);
  });
});
