// The film extension (docs/design/script-extensions.md A.10, C.11, D.3): `subtitle` and `chapter`, and the short operator name `picture`
// (`export picture(name = "pump-room")`, the operator `film.picture`). Recording collects the cues into sidecar files (src/anim/record/sidecars.ts):
// WebVTT subtitles, WebVTT chapters and the stills; `xray film` writes them next to the video with a film.json.

import type { DiagnosticTemplate, ScriptExtension, Str } from '../types';
import type { Num } from '../types';
import { isPictureName, pictureNameFix } from '../../../record/sidecars';

interface SubtitleNode {
  text: Str;
  for?: Num;
}
interface ChapterNode {
  title: Str;
}

/** Seconds a subtitle shows when the script says nothing: 2 s and 1 s per 15 characters, at most 8 s. */
export const subtitleSeconds = (text: string): number => Math.min(8, 2 + Math.ceil(text.length / 15));

export const FILM_DIAGNOSTICS: Record<string, DiagnosticTemplate> = {
  'film.picture-name': { severity: 'error', message: 'The picture name "{name}" cannot be a file name.', hint: 'Use letters, digits, spaces, `-` and `_`: export picture(name = "{good}").' },
  'film.empty': { severity: 'error', message: 'A {what} needs some text.', hint: 'For example: {example}.' },
};

export const FILM_EXTENSION: ScriptExtension = {
  ns: 'film',
  title: 'Film',
  summary: 'Subtitles, chapters and pictures for a rendered film.',
  opAliases: { picture: 'film.picture' },
  opChecks: {
    'film.picture': (p) => {
      const name = typeof p['name'] === 'string' ? p['name'] : 'picture';
      return isPictureName(name) ? null : { code: 'film.picture-name', args: { name, good: pictureNameFix(name) }, param: 'name' };
    },
  },
  statements: [
    {
      word: 'subtitle',
      kind: 'film.subtitle',
      usage: 'subtitle "text" [for N seconds]',
      parse(p): SubtitleNode {
        const text = p.str('the subtitle text');
        const o = p.options(['for']);
        return { text, ...(o.for ? { for: o.for } : {}) };
      },
      compile(node, c, t) {
        const n = node as SubtitleNode;
        const text = c.text(n.text).trim();
        if (text === '') throw c.err('film.empty', n.text, { what: 'subtitle', example: 'subtitle "Keep clear of the pump." for 4 seconds' });
        const dur = c.secs(n.for, subtitleSeconds(text), 'The time');
        c.emit({ kind: 'subtitle', at: t, dur, text }, n.text);
        return t + dur;
      },
    },
    {
      word: 'chapter',
      kind: 'film.chapter',
      usage: 'chapter "Title"',
      parse(p): ChapterNode {
        const title = p.str('the chapter title');
        p.end([], 'A chapter statement is `chapter "Title"`.');
        return { title };
      },
      compile(node, c, t) {
        const n = node as ChapterNode;
        const title = c.text(n.title).trim();
        if (title === '') throw c.err('film.empty', n.title, { what: 'chapter', example: 'chapter "Pump area"' });
        c.emit({ kind: 'chapter', at: t, dur: 0, title }, n.title);
        return t;
      },
    },
  ],
  diagnostics: FILM_DIAGNOSTICS,
  help: [
    {
      id: 'film.subtitle',
      group: 'Film',
      syntax: 'subtitle "text" [for N seconds]',
      summary: 'Narration for the film. It is written to the .vtt subtitle file of a recording (also when the export leaves the captions out) and is not drawn in the picture; use `caption` for text in the picture. Like `caption` it waits: the next statement starts when it ends, so put it in `together` to speak over a move. Without `for` it lasts 2 seconds plus 1 per 15 characters, at most 8.',
      example: 'subtitle "Keep 3 metres clear of the pump while it is lifted." for 4 seconds',
    },
    {
      id: 'film.chapter',
      group: 'Film',
      syntax: 'chapter "Title"',
      summary: 'Mark a chapter at this moment. A recording writes the chapters to a .chapters.vtt file (and, with `xray film`, to film.json). It takes no time.',
      example: 'chapter "Pump area"',
    },
    {
      id: 'film.picture',
      group: 'Film',
      syntax: 'export picture(name = "pump-room" [, hud = true])',
      summary: 'Save a still. In a recording it is the composed frame (with the HUD unless `hud = false`) and goes next to the video as <name>.png; in live play the browser downloads a PNG of the view.',
      example: 'export picture(name = "pump-room")',
    },
  ],
  examples: [
    {
      name: 'Narrated chapters',
      text: ['chapter "Overview"', 'subtitle "The whole site." for 3 seconds', 'chapter "Closer"', 'together', '  subtitle "A closer look at the pumps." for 3 seconds', '  fly to class IfcPump over 3 seconds', 'end together'].join('\n'),
    },
  ],
  grammar: { ebnf: '', keywords: ['subtitle', 'chapter', 'picture'] },
};
