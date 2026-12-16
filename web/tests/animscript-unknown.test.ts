// Step A of docs/design/script-objects-checks.md: a property the viewer cannot know is a third state, `is unknown`.
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import type { CompileOptions } from '../src/anim/script/compiler';
import { parseScript } from '../src/anim/script/parser';
import { runTask } from '../src/anim/script/task';
import type { TaskIo, TaskResult } from '../src/anim/script/task';
import type { ElementRef } from '../src/anim/score';
import { UNKNOWN, showVal, sameVal, typeName } from '../src/anim/script/values';

// a1 has the property, a2 is known to lack it (empty), a3 is in a file the viewer cannot read (unknown)
const HAS: Record<string, Record<string, string | number | boolean>> = { a1: { 'Pset_X.Y': 'EI 60', class: 'IfcDoor' }, a2: { class: 'IfcDoor' }, a3: { class: 'IfcDoor' } };
const resolve = (ref: ElementRef): string[] | null => {
  if ('all' in ref) return Object.keys(HAS);
  if ('globalIds' in ref) return ref.globalIds;
  if ('query' in ref) return ref.query.includes('a3') ? ['a3'] : ref.query.includes('IfcDoor') ? Object.keys(HAS) : [];
  return [];
};
const elementField = (g: string, f: string): string | number | boolean | null => HAS[g]?.[f] ?? null;
const OPTS: CompileOptions = { resolve, elementField, propertyUnknown: (g) => g === 'a3' };

function io(): { io: TaskIo; ctl: AbortController } {
  const ctl = new AbortController();
  let clock = 0;
  return {
    ctl,
    io: { async runOp() { return { ok: true, value: {} }; }, say: () => undefined, sleep: async (ms) => { clock += ms; }, now: () => clock, signal: ctl.signal },
  };
}
const run = (text: string, o: CompileOptions = OPTS): Promise<TaskResult> => runTask(`script task\n${text}`, o, io().io);
const logs = async (text: string): Promise<string[]> => {
  const r = await run(text);
  expect(r.diagnostics.filter((d) => d.severity === 'error'), text).toEqual([]);
  return r.log;
};
const has = (id: string): string => `property "Pset_X.Y" of element "${id}"`;

const ONE = 'repeat for each element in where globalid = "a3"\n';
describe('is unknown', () => {
  it('parses, with and without not', () => {
    for (const t of ['if v is unknown then', 'if v is not unknown then']) {
      const p = parseScript(`script task\n${t}\n  log "x"\nend if`);
      expect(p.errors.filter((e) => e.severity === 'error'), t).toEqual([]);
    }
  });

  it('a value the file has is neither empty nor unknown; one it lacks is empty; one the viewer cannot know is unknown and not empty', async () => {
    const out = await logs([
      'repeat for each element in class IfcDoor',
      '  put property "Pset_X.Y" of it into v',
      '  put the globalid of it into g',
      '  if v is unknown then log g & " unknown"',
      '  if v is empty then log g & " empty"',
      '  if v is not empty then log g & " not empty"',
      '  if v is not unknown then log g & " known"',
      'end repeat',
    ].join('\n'));
    expect(out).toEqual(['a1 not empty', 'a1 known', 'a2 empty', 'a2 known', 'a3 unknown', 'a3 not empty']);
  });

  it('an unknown value reads as empty text', async () => {
    const out = await logs(ONE + [
      '  put property "Pset_X.Y" of it into v',
      '  log "[" & v & "]"',
      '  if v = "" then log "equals empty text"',
      '  if property "Pset_X.Y" of it is unknown then log "direct"',
      '  if property "Pset_X.Y" of it is not unknown then log "not direct"',
      'end repeat',
    ].join('\n'));
    expect(out).toEqual(['[]', 'equals empty text', 'direct']);
  });

  it('a name that is not a property (the class) is never unknown', async () => {
    const out = await logs(ONE + '  if the class of it is unknown then log "unknown"\n  if the class of it is not unknown then log "known"\nend repeat');
    expect(out).toEqual(['known']);
  });

  it('without a propertyUnknown option nothing is unknown (as before)', async () => {
    const r = await run(ONE + '  if property "Pset_X.Y" of it is unknown then log "unknown"\n  if property "Pset_X.Y" of it is empty then log "empty"\nend repeat', { resolve, elementField });
    expect(r.log).toEqual(['empty']);
  });

  it('a film sees it too', () => {
    const s = compileScript(ONE + '  if property "Pset_X.Y" of it is unknown then\n    caption "unknown" for 1 seconds\n  else\n    caption "known" for 1 seconds\n  end if\nend repeat', OPTS);
    expect(s.errors.filter((e) => e.severity === 'error')).toEqual([]);
    const titles = s.score!.cues.filter((c) => c.kind === 'caption').map((c) => (c as { title?: string }).title);
    expect(titles).toEqual(['unknown']);
  });

  it('the value helpers', () => {
    expect(showVal(UNKNOWN)).toBe('');
    expect(typeName(UNKNOWN)).toBe('an unknown value');
    expect(sameVal(UNKNOWN, '')).toBe(true);
    expect(sameVal(UNKNOWN, 'x')).toBe(false);
  });
});
