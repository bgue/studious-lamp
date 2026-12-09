// The sidecar files of a film (docs/design/script-extensions.md A.8, C.11, D.3): WebVTT subtitles, WebVTT chapters, the names of the
// stills and the film.json that lists them. Pure: the recorder (session.ts) and the `xray film` command use it; nothing here touches the viewer.
//
// What the cues are: `subtitle` (text over `dur` seconds), `chapter` (an instant) and the operator `film.picture` run by `export picture(...)`
// (an `op` cue with `export: true`). A subtitle is collected whether or not the export draws captions into the frames.

import type { Cue } from '../score';

export interface SubtitleItem {
  start: number;
  end: number;
  text: string;
}
export interface ChapterItem {
  at: number;
  title: string;
}
export interface PictureItem {
  at: number;
  name: string;
  /** Draw the HUD (timer, progress bar, captions) into the still. Off unless the script says `hud = true`. */
  hud: boolean;
  /** Optional output of `export picture(width = ..., format = "jpg")` (the same options as the operator `still.take`); absent: the size of the film and png. */
  out?: { width?: number; height?: number; scale?: number; format?: 'png' | 'jpg'; background?: string; transparent?: boolean };
  /** Index of the cue in the score: cues of the same time before it belong to the picture, cues after it do not. */
  order: number;
}
export interface Sidecars {
  subtitles: SubtitleItem[];
  chapters: ChapterItem[];
  pictures: PictureItem[];
}

/** The operator ids of the still (`picture` is the short name; the compiler may leave it as written). */
export const PICTURE_OPS: readonly string[] = ['film.picture', 'picture'];

// ---------------------------------------------------------------- picture names

/** Letters, digits, spaces, `-` and `_`; starts with a letter or digit, no space at the end, at most 80 characters. */
export const isPictureName = (name: string): boolean => name.length <= 80 && /^[\p{L}\p{N}](?:[\p{L}\p{N} _-]*[\p{L}\p{N}_-])?$/u.test(name);

/** The message for a name that cannot be a file name (catalogue code `film.picture-name`); null when the name is fine. */
export function pictureNameProblem(name: string): string | null {
  if (isPictureName(name)) return null;
  return `The picture name "${name}" cannot be a file name.`;
}

/** The nearest good name, for the hint: bad characters become `-`. */
export function pictureNameFix(name: string): string {
  const s = name.replace(/[^\p{L}\p{N} _-]+/gu, '-').replace(/^[-_ ]+|[ ]+$/g, '').slice(0, 80);
  return s === '' ? 'picture' : s;
}

/** `<name>.png` for a picture of the script. A name that is not good is repaired, so a recording never fails on it. */
export const pictureFileName = (name: string, format: 'png' | 'jpg' = 'png'): string => `${isPictureName(name) ? name : pictureNameFix(name)}.${format}`;

/** The size and format options of a `film.picture` cue, from its parameters (only what is given and fits). */
export function pictureOutput(params: Readonly<Record<string, unknown>>): PictureItem['out'] | undefined {
  const o: NonNullable<PictureItem['out']> = {};
  for (const k of ['width', 'height'] as const) if (typeof params[k] === 'number' && params[k] > 0) o[k] = Math.round(params[k] as number);
  if (typeof params['scale'] === 'number' && params['scale'] > 0) o.scale = params['scale'];
  if (params['format'] === 'png' || params['format'] === 'jpg') o.format = params['format'];
  if (typeof params['background'] === 'string') o.background = params['background'];
  if (params['transparent'] === true) o.transparent = true;
  return Object.keys(o).length ? o : undefined;
}

// ---------------------------------------------------------------- collecting

/** The subtitles, chapters and pictures of a score, in time order. A picture name repeated gets -2, -3, ... so no file overwrites another. */
export function collectSidecars(cues: readonly Cue[]): Sidecars {
  const subtitles: SubtitleItem[] = [];
  const chapters: ChapterItem[] = [];
  const pictures: PictureItem[] = [];
  for (const [order, c] of cues.entries()) {
    if (c.kind === 'subtitle') subtitles.push({ start: c.at, end: c.at + Math.max(0, c.dur), text: c.text });
    else if (c.kind === 'chapter') chapters.push({ at: c.at, title: c.title });
    else if (c.kind === 'op' && c.export === true && PICTURE_OPS.includes(c.op)) {
      const raw = typeof c.params['name'] === 'string' ? (c.params['name'] as string).trim() : '';
      const out = pictureOutput(c.params);
      pictures.push({ at: c.at, name: raw === '' ? 'picture' : isPictureName(raw) ? raw : pictureNameFix(raw), hud: c.params['hud'] === true, ...(out ? { out } : {}), order });
    }
  }
  const byTime = <T>(a: T[], at: (x: T) => number): T[] => a.map((x, i) => ({ x, i })).sort((p, q) => at(p.x) - at(q.x) || p.i - q.i).map((p) => p.x);
  const seen = new Map<string, number>();
  const unique = byTime(pictures, (p) => p.at).map((p) => {
    const n = (seen.get(p.name.toLowerCase()) ?? 0) + 1;
    seen.set(p.name.toLowerCase(), n);
    return n === 1 ? p : { ...p, name: `${p.name}-${n}` };
  });
  return { subtitles: byTime(subtitles, (s) => s.start), chapters: byTime(chapters, (x) => x.at), pictures: unique };
}

// ---------------------------------------------------------------- WebVTT

/** `HH:MM:SS.mmm` */
export function vttTime(seconds: number): string {
  const ms = Math.max(0, Math.round(seconds * 1000));
  const h = Math.floor(ms / 3_600_000);
  const m = Math.floor((ms % 3_600_000) / 60_000);
  const s = Math.floor((ms % 60_000) / 1000);
  const p = (n: number, w = 2): string => String(n).padStart(w, '0');
  return `${p(h)}:${p(m)}:${p(s)}.${p(ms % 1000, 3)}`;
}

/** Text of a cue: `&`, `<` and `>` escaped, no blank line (it would end the cue) and no `-->` (it would read as a timing line). */
export function vttText(text: string): string {
  const lines = text
    .replace(/\r\n?/g, '\n')
    .split('\n')
    .map((l) => l.trim().replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'))
    .filter((l) => l !== '');
  return lines.join('\n') || ' ';
}

/** The subtitle file, or null when the film has no subtitles. */
export function subtitlesVtt(items: readonly SubtitleItem[]): string | null {
  if (items.length === 0) return null;
  const body = items.map((s, i) => `${i + 1}\n${vttTime(s.start)} --> ${vttTime(Math.max(s.end, s.start + 0.001))}\n${vttText(s.text)}`);
  return `WEBVTT\n\n${body.join('\n\n')}\n`;
}

/** The chapters file: each chapter lasts until the next starts, the last until the end of the film. Null when there are none. */
export function chaptersVtt(items: readonly ChapterItem[], duration: number): string | null {
  if (items.length === 0) return null;
  const body = items.map((c, i) => {
    const next = items[i + 1]?.at ?? Math.max(duration, c.at);
    return `${i + 1}\n${vttTime(c.at)} --> ${vttTime(Math.max(next, c.at + 0.001))}\n${vttText(c.title)}`;
  });
  return `WEBVTT\n\n${body.join('\n\n')}\n`;
}

// ---------------------------------------------------------------- film.json

export interface FilmInfo {
  script: string;
  model: string;
  duration: number;
  fps: number;
  width: number;
  height: number;
  video: { file: string; bytes: number; frames: number; format: string } | null;
  subtitlesFile: string | null;
  chaptersFile: string | null;
  sidecars: Sidecars;
  stills: Array<{ name: string; file: string; at: number; width: number; height: number; bytes: number }>;
  diagnostics: Array<{ severity: string; line: number; col: number; code?: string; message: string }>;
}

/** The film.json of `xray film`: what the film is and where each file is, with the chapters at their times. */
export function filmJson(i: FilmInfo): Record<string, unknown> {
  const r3 = (n: number): number => Math.round(n * 1000) / 1000;
  return {
    schema: 'xray-film/1',
    script: i.script,
    model: i.model,
    duration: r3(i.duration),
    fps: i.fps,
    size: { width: i.width, height: i.height },
    video: i.video,
    subtitles: { file: i.subtitlesFile, cues: i.sidecars.subtitles.map((s) => ({ start: r3(s.start), end: r3(s.end), text: s.text })) },
    chapters: { file: i.chaptersFile, items: i.sidecars.chapters.map((c) => ({ at: r3(c.at), title: c.title })) },
    stills: i.stills.map((s) => ({ ...s, at: r3(s.at) })),
    diagnostics: i.diagnostics,
  };
}

// ---------------------------------------------------------------- the recorder and the operator meet here

let recordingDepth = 0;
let lastRecordingEnd = 0;
/** A recording is running (or ended a moment ago): `film.picture` does nothing, the recorder saves the stills itself. */
const GRACE_MS = 2500;

export function beginRecording(): () => void {
  recordingDepth++;
  let done = false;
  return () => {
    if (done) return;
    done = true;
    recordingDepth--;
    lastRecordingEnd = Date.now();
  };
}

/** The operator asks before it downloads a picture of the live view. The cue of a recording runs a moment after the frame it belongs to, so a short grace follows the end. */
export const recordingActive = (now = Date.now()): boolean => recordingDepth > 0 || now - lastRecordingEnd < GRACE_MS;
