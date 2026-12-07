// Manifests of the photo operators: add a picture to an issue, list the pictures of an issue, remove one. Data only: the implementation is in
// `photoOpsImpl.ts`, loaded on the first run. An issue is given by its number (the pin number, #7 in the list).
// A picture is handled like any photo: upright, at most 2048 px, no Exif. The bytes never go into the ledger (the params are private).

import type { AnyOp } from '../ops/types';

const ISSUE = { type: 'integer', minimum: 1, description: 'The number of the issue (its pin number, #7 in the list).' } as const;

export const PHOTO_OPS: AnyOp[] = [
  {
    id: 'issues.photoAdd', label: 'Issues: add a photo', group: 'Issues', version: 1, effect: 'write', needs: [], undo: 'none',
    surfaces: ['palette', 'cli', 'mcp'], ledger: 'run', replay: 'note',
    description: 'Add a picture to an issue, with a caption and an optional markup layer (arrows, circles, lines, text, as fractions of the picture). In the viewer the picture is made upright, scaled to 2048 px and re-encoded without Exif. On the command line (--issues FILE.bcfzip, written under --out) the file must be a JPEG that is upright, at most 2048 px on the long side; Artist, serial numbers, maker notes and the like are cut out of the Exif block, the time and position of the photo stay; a picture that needs more is refused with the reason.',
    params: {
      type: 'object',
      properties: {
        issue: ISSUE,
        file: { type: 'object', format: 'file', description: 'The picture, a JPEG (or PNG in the viewer). In the viewer the file picker opens when it and data are absent.' },
        data: { type: 'string', 'x-private': true, maxLength: 20000000, description: 'The picture as base64 instead of a file.' },
        caption: { type: 'string', 'x-private': true, maxLength: 500, default: '', description: 'The caption. May be empty.' },
        takenAt: { type: 'string', maxLength: 40, description: 'When the picture was taken, an ISO time. Now when absent.' },
        markup: { type: 'array', 'x-private': true, maxItems: 400, items: { type: 'object' }, description: 'Marks over the picture: {kind: arrow|circle|pen|text, colour: "#rrggbb", points: [[x, y], ...] (0..1, x right, y down), text}.' },
      },
      required: ['issue'],
      additionalProperties: false,
    },
    result: { type: 'object', properties: { issue: { type: 'integer' }, id: { type: 'string' }, width: { type: 'integer' }, height: { type: 'integer' }, marks: { type: 'integer' } } },
    load: () => import('./photoOpsImpl').then((m) => m.photoAdd),
  },
  {
    id: 'issues.photoList', label: 'Issues: list the photos of an issue', group: 'Issues', version: 1, effect: 'read', needs: [], undo: 'none',
    surfaces: ['palette', 'cli', 'mcp', 'script'], ledger: 'never', replay: 'note',
    description: 'The photos of one issue: id, caption, time, size and the number of marks. The pictures themselves are not in the result.',
    params: { type: 'object', properties: { issue: ISSUE }, required: ['issue'], additionalProperties: false },
    result: { type: 'object', properties: { issue: { type: 'integer' }, photos: { type: 'array' } } },
    load: () => import('./photoOpsImpl').then((m) => m.photoList),
  },
  {
    id: 'issues.photoRemove', label: 'Issues: remove a photo', group: 'Issues', version: 1, effect: 'write', needs: [], undo: 'own',
    surfaces: ['palette', 'cli', 'mcp'], ledger: 'run', replay: 'note',
    description: 'Remove one photo from an issue, by the id issues.photoList gives. In the viewer the removal can be undone.',
    params: {
      type: 'object',
      properties: { issue: ISSUE, id: { type: 'string', maxLength: 64, description: 'The id of the photo, or its first characters when they are unique.' } },
      required: ['issue', 'id'],
      additionalProperties: false,
    },
    result: { type: 'object', properties: { issue: { type: 'integer' }, removed: { type: 'string' } } },
    load: () => import('./photoOpsImpl').then((m) => m.photoRemove),
  },
];
