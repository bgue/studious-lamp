// The film extension and the sidecars (docs/design/script-extensions.md D.3): subtitle, chapter, export picture; VTT writers; picture names;
// the recording scenario (two chapters, three subtitles, HUD off).
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import type { Cue } from '../src/anim/score';
import { createRegistry } from '../src/ops/registry';
import { registerBuiltinOps } from '../src/ops/builtin';
import { beginRecording, chaptersVtt, collectSidecars, filmJson, isPictureName, pictureFileName, pictureNameFix, pictureNameProblem, recordingActive, subtitlesVtt, vttText, vttTime } from '../src/anim/record/sidecars';
import { sanitizeOptions } from '../src/anim/record/options';

const ops = createRegistry();
registerBuiltinOps(ops);
const compile = (t: string) => compileScript(t, { ops });
const cuesOf = (t: string): Cue[] => {
  const r = compile(t);
  expect(r.errors.filter((e) => e.severity === 'error').map((e) => e.message)).toEqual([]);
  return r.score!.cues;
};

describe('score cues of the film statements', () => {
  it('chapter is one instant cue', () => {
    const c = cuesOf('wait 1 second\nchapter "Pump area"');
    expect(c.find((x) => x.kind === 'chapter')).toMatchObject({ kind: 'chapter', at: 1, dur: 0, title: 'Pump area' });
  });
  it('subtitle waits for its time', () => {
    const r = compile('subtitle "Keep clear." for 3 seconds\nchapter "Next"');
    expect(r.score!.cues.find((x) => x.kind === 'subtitle')).toMatchObject({ at: 0, dur: 3, text: 'Keep clear.' });
    expect(r.score!.cues.find((x) => x.kind === 'chapter')!.at).toBe(3);
  });
  it('export film.picture is an op cue with export: true', () => {
    const c = cuesOf('export picture(name = "p101-exclusion")');
    expect(c.find((x) => x.kind === 'op')).toMatchObject({ kind: 'op', export: true, params: { name: 'p101-exclusion' } });
  });
  it('an empty subtitle or chapter is film.empty', () => {
    expect(compile('subtitle ""').errors.some((e) => e.code === 'film.empty')).toBe(true);
    expect(compile('chapter ""').errors.some((e) => e.code === 'film.empty')).toBe(true);
  });
});

describe('picture names (catalogue 37)', () => {
  it('accepts file-safe names', () => {
    for (const n of ['p101-exclusion', 'Crane swing', 'a_b-1', 'Zimmer 2']) expect(isPictureName(n)).toBe(true);
  });
  it('rejects paths, dots, empty, long and leading or trailing blanks', () => {
    for (const n of ['', '../x', 'a/b', 'a.png', ' a', 'a ', 'x'.repeat(81), 'a:b']) expect(isPictureName(n)).toBe(false);
    expect(pictureNameProblem('a/b')).toContain('cannot be a file name');
    expect(pictureNameProblem('fine')).toBeNull();
  });
  it('repairs a name for the file', () => {
    expect(pictureNameFix('a/b:c')).toBe('a-b-c');
    expect(pictureNameFix('///')).toBe('picture');
    expect(pictureFileName('a/b')).toBe('a-b.png');
    expect(pictureFileName('ok name')).toBe('ok name.png');
  });
});

describe('WebVTT writers', () => {
  it('times are HH:MM:SS.mmm', () => {
    expect(vttTime(0)).toBe('00:00:00.000');
    expect(vttTime(3.5)).toBe('00:00:03.500');
    expect(vttTime(3661.0014)).toBe('01:01:01.001');
    expect(vttTime(-2)).toBe('00:00:00.000');
  });
  it('text is escaped and cannot end the cue early', () => {
    expect(vttText('a & b <c>')).toBe('a &amp; b &lt;c&gt;');
    expect(vttText('one\n\ntwo')).toBe('one\ntwo');
    expect(vttText('x --> y')).not.toContain('-->');
  });
  it('subtitles and chapters files', () => {
    expect(subtitlesVtt([])).toBeNull();
    expect(chaptersVtt([], 5)).toBeNull();
    const s = subtitlesVtt([{ start: 1, end: 2.5, text: 'Hi' }])!;
    expect(s).toBe('WEBVTT\n\n1\n00:00:01.000 --> 00:00:02.500\nHi\n');
    const c = chaptersVtt([{ at: 0, title: 'A' }, { at: 2, title: 'B' }], 6)!;
    expect(c).toContain('00:00:00.000 --> 00:00:02.000\nA');
    expect(c).toContain('00:00:02.000 --> 00:00:06.000\nB');
  });
});

describe('collectSidecars and film.json', () => {
  it('numbers repeated picture names', () => {
    const cues = cuesOf('export picture(name = "a")\nwait 1 second\nexport picture(name = "a")\nexport picture(name = "b")');
    expect(collectSidecars(cues).pictures.map((p) => [p.name, p.at])).toEqual([['a', 0], ['a-2', 1], ['b', 1]]);
  });
  it('the recording scenario: 6 seconds, two chapters, three subtitles, HUD off', () => {
    const text = [
      'chapter "Intro"',
      'subtitle "One" for 2 seconds',
      'chapter "Middle"',
      'subtitle "Two" for 2 seconds',
      'subtitle "Three" for 2 seconds',
    ].join('\n');
    const r = compile(text);
    expect(r.errors).toEqual([]);
    const score = r.score!;
    const opts = sanitizeOptions({ hud: false });
    expect(opts.hud).toBe(false);
    const side = collectSidecars(score.cues);
    const vtt = subtitlesVtt(side.subtitles)!;
    expect(vtt.match(/-->/g)).toHaveLength(3);
    expect(side.chapters.map((c) => [c.at, c.title])).toEqual([[0, 'Intro'], [2, 'Middle']]);
    const ch = chaptersVtt(side.chapters, score.duration)!;
    expect(ch.match(/-->/g)).toHaveLength(2);
    expect(ch).toContain('00:00:02.000 --> ');
    const j = filmJson({ script: 's', model: 'm', duration: score.duration, fps: 30, width: 8, height: 6, video: null, subtitlesFile: 's.vtt', chaptersFile: 's.chapters.vtt', sidecars: side, stills: [], diagnostics: [] });
    expect(j['schema']).toBe('xray-film/1');
    expect((j['diagnostics'] as unknown[]).length).toBe(0);
  });
});

describe('recording flag', () => {
  it('is on while recording and for a grace afterwards', () => {
    const end = beginRecording();
    expect(recordingActive()).toBe(true);
    end();
    expect(recordingActive()).toBe(true);
    expect(recordingActive(Date.now() + 10_000)).toBe(false);
  });
});

describe('export picture (short name) and its name check at compile time (catalogue 37)', () => {
  it('compiles to film.picture', () => {
    const c = cuesOf('export picture(name = "pump room")');
    expect(c.find((x) => x.kind === 'op')).toMatchObject({ op: 'film.picture', export: true });
  });
  it('a bad name is film.picture-name at the parameter', () => {
    const e = compile('export picture(name = "a/b")').errors.find((x) => x.severity === 'error');
    expect(e?.code).toBe('film.picture-name');
    expect(e?.message).toContain('cannot be a file name');
  });
});
