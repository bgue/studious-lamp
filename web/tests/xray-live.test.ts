// The pure parts of `xray live` (tools/xray/live-lib.mjs, live.mjs): chunk completeness, dot commands, the prelude, the history file, completion.
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
// @ts-expect-error plain JS module
import * as lib from '../tools/xray/live-lib.mjs';
// @ts-expect-error plain JS module
import { parseLiveArgs, safeName } from '../tools/xray/live.mjs';

describe('dot commands', () => {
  it('parses a command, its words and quoted words', () => {
    expect(lib.parseDot('.shot "my plan" 800x600')).toEqual({ cmd: '.shot', rest: '"my plan" 800x600', args: ['my plan', '800x600'] });
    expect(lib.parseDot('  .QUIT ').cmd).toBe('.quit');
    expect(lib.parseDot('.exit').cmd).toBe('.quit');
    expect(lib.parseDot('.js').rest).toBe('');
  });
  it('leaves script lines alone', () => {
    expect(lib.parseDot('mode solid')).toBeNull();
    expect(lib.parseDot('...')).toBeNull();
    expect(lib.parseDot('')).toBeNull();
  });
  it('reads k=v pairs as JSON when they are', () => {
    expect(lib.parseKv(['n=3', 'on=true', 'name="a b"', 'where="class = x"'])).toEqual({ n: 3, on: true, name: 'a b', where: 'class = x' });
    expect(() => lib.parseKv(['oops'])).toThrow(/name=value/);
  });
  it('reads sizes and on/off', () => {
    expect(lib.parseSize('960x600')).toEqual({ width: 960, height: 600 });
    expect(lib.parseSize('big')).toBeNull();
    expect([lib.parseOnOff('on'), lib.parseOnOff('off'), lib.parseOnOff('maybe')]).toEqual([true, false, null]);
  });
});

describe('chunk completeness', () => {
  it('counts blocks by keyword when the compiler cannot be asked', () => {
    expect(lib.blockDepth('mode solid')).toBe(0);
    expect(lib.blockDepth('repeat with a from 0 to 3')).toBe(1);
    expect(lib.blockDepth('repeat with a from 0 to 3\n  if a = 1 then\n    mode solid\n  end if')).toBe(1);
    expect(lib.blockDepth('repeat 2 times\nend repeat')).toBe(0);
    expect(lib.blockDepth('if a = 1 then mode solid')).toBe(0);
    expect(lib.blockDepth('if a = 1 then')).toBe(1);
    expect(lib.blockDepth('on foo x\n  log x\nend foo')).toBe(0);
    expect(lib.blockDepth('function f n\n return n')).toBe(1);
    expect(lib.blockDepth('together\n mode solid -- end together')).toBe(1);
    expect(lib.blockDepth('log "end repeat"')).toBe(0);
    expect(lib.blockDepth('try\n  log "a"')).toBe(1);
    expect(lib.blockDepth('try\n  log "a"\ncatch e\n  log "b"')).toBe(1);
    expect(lib.blockDepth('try\n  log "a"\ncatch\n  log "b"\nend try')).toBe(0);
    expect(lib.blockDepth('on error continue')).toBe(0);
  });
  it('asks the diagnostics: block.unclosed means more lines are coming', () => {
    expect(lib.isIncomplete([{ severity: 'error', code: 'block.unclosed-plain' }])).toBe(true);
    expect(lib.isIncomplete([{ severity: 'error', code: 'value.type' }])).toBe(false);
    expect(lib.isIncomplete([{ severity: 'warning', code: 'block.unclosed-plain' }])).toBe(false);
    expect(lib.isIncomplete([])).toBe(false);
  });
  it('knows a blank chunk', () => {
    expect(lib.isBlank('\n  -- nothing\n# also nothing\n')).toBe(true);
    expect(lib.isBlank('mode solid')).toBe(false);
    expect(lib.isBlank('tint #ff0000')).toBe(false);
  });
});

describe('prelude', () => {
  const handler = 'on twice n\n  log n\n  log n\nend twice\n';
  it('extracts top-level definitions only', () => {
    const defs = lib.extractDefinitions(`use "Lib"\nparam floor default "L1"\n${handler}repeat 2 times\n  log "x"\nend repeat\nfunction f n\n  return n\nend f\n`);
    expect(defs.map((d: { kind: string; name: string }) => `${d.kind}:${d.name}`)).toEqual(['use:use "lib"', 'param:floor', 'on:twice', 'function:f']);
    expect(defs[2].text).toBe('on twice n\n  log n\n  log n\nend twice');
  });
  it('prepends what was learnt and counts the lines it adds', () => {
    const p = new lib.Prelude();
    expect(p.compose('log "a"')).toEqual({ text: 'log "a"', offset: 0 });
    expect(p.absorb(handler + 'twice "x"\n')).toBe(1);
    const c = p.compose('twice "y"');
    expect(c.text).toBe(`${handler}twice "y"`);
    expect(c.offset).toBe(4);
    expect(lib.chunkLine(6, c.offset)).toBe(2);
    expect(lib.chunkLine(3, c.offset)).toBeNull();
  });
  it('lets a chunk define a name again; the new one replaces the old', () => {
    const p = new lib.Prelude();
    p.absorb('on foo\n  log "one"\nend foo');
    const c = p.compose('on foo\n  log "two"\nend foo\nfoo');
    expect(c.text.match(/on foo/g)).toHaveLength(1);
    p.absorb('on foo\n  log "two"\nend foo');
    expect(p.size).toBe(1);
    expect(p.compose('foo').text).toContain('"two"');
  });
  it('puts use, then param, then the definitions first; .set params replace each other', () => {
    const p = new lib.Prelude();
    p.absorb('on foo\n  log "one"\nend foo\nuse "Lib"\n');
    p.setParam('floor', '"L1"');
    p.setParam('floor', '"L2"');
    expect(p.compose('foo').text.split('\n').slice(0, 5)).toEqual(['use "Lib"', 'param floor default "L2"', 'on foo', '  log "one"', 'end foo']);
    p.reset();
    expect(p.size).toBe(0);
  });
  it('turns a value into a param default', () => {
    expect(lib.paramText('a "b"')).toEqual({ text: '"a \\"b\\""' });
    expect(lib.paramText(3)).toEqual({ text: '3' });
    expect(lib.paramText(true)).toEqual({ text: 'yes' });
    expect(lib.paramText({}).error).toMatch(/text, a number/);
  });
});

describe('history', () => {
  it('keeps the newest 1000 lines', () => {
    const lines = Array.from({ length: 1500 }, (_, i) => `l${i}`);
    const kept = lib.capHistory(lines);
    expect(kept).toHaveLength(1000);
    expect(kept[0]).toBe('l500');
    expect(lib.capHistory(['a'], 5)).toEqual(['a']);
  });
  it('writes and reads the file, capped', () => {
    const dir = mkdtempSync(join(tmpdir(), 'xray-hist-'));
    try {
      const f = join(dir, 'h');
      expect(lib.loadHistory(f)).toEqual([]);
      lib.saveHistory(f, ['a', 'b', 'c'], 2);
      expect(readFileSync(f, 'utf8')).toBe('b\nc\n');
      expect(lib.loadHistory(f)).toEqual(['b', 'c']);
    } finally { rmSync(dir, { recursive: true, force: true }); }
  });
  it('does not remember blank lines or immediate repeats', () => {
    let h: string[] = [];
    for (const l of ['a', 'a', '  ', 'b', 'a']) h = lib.pushHistory(h, l);
    expect(h).toEqual(['a', 'b', 'a']);
  });
});

describe('completion and output', () => {
  it('completes dot commands, keywords and on/off', () => {
    expect(lib.complete('.ve')[0]).toEqual(['.verbose']);
    expect(lib.complete('.verbose o')[0]).toEqual(['on', 'off']);
    expect(lib.complete('.mode f')[0]).toEqual(['film']);
    expect(lib.complete('.load /x', () => ['/x/a.xrayanim', '/y'])[0]).toEqual(['/x/a.xrayanim']);
    const [hits, part] = lib.complete('repeat with a from 0 to 3\n'.trim().split('\n')[0] + ' sec');
    expect(part).toBe('sec');
    expect(hits).toContain('seconds');
    expect(lib.complete('mode ')[0]).toEqual([]);
  });
  it('cuts long JSON', () => {
    expect(lib.compactJson({ a: 1 })).toBe('{"a":1}');
    expect(lib.compactJson('x'.repeat(50), 10)).toMatch(/\.\.\. \(52 characters/);
    expect(lib.compactJson('x'.repeat(50), 0)).toHaveLength(52);
  });
  it('keeps file names inside the out folder', () => {
    expect(safeName('plan.png')).toBe('plan.png');
    expect(safeName('sub/dir/a.json')).toBe('sub/dir/a.json');
    expect(safeName('../../etc/passwd')).toBe('passwd');
    expect(safeName('/abs/x.txt')).toBe('abs/x.txt');
  });
  it('reads the command line', () => {
    expect(parseLiveArgs(['a.ifc', '--out', 'o', '--show', '--size=800x600'])).toEqual({ _: ['a.ifc'], out: 'o', show: true, size: '800x600' });
    expect(parseLiveArgs(['a.ifc', '--tree', 'a.tree.json', '--tree=b.tree.json'])).toEqual({ _: ['a.ifc'], tree: ['a.tree.json', 'b.tree.json'] });
    expect(() => parseLiveArgs(['--nope'])).toThrow(/unknown option/);
    expect(() => parseLiveArgs(['--out'])).toThrow(/needs a value/);
  });
});
