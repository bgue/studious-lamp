// Manifests of the operators of "Export for the field": select issues (and read the selection), the PDF sheets, and the one-step export.
// Data only: the code is in `fieldExportOpImpl.ts`, loaded on the first run.

import type { AnyOp } from '../ops/types';

const IDS = { type: 'array', items: { type: 'string', maxLength: 120 }, maxItems: 2000, description: 'Issues by pin number (12 or #12), external id or guid.' } as const;
const CAPTIONS = { type: 'array', items: { type: 'string', maxLength: 80 }, maxItems: 6, description: 'Short text beside each pin: number, id (external id, serial or element tag), tags, title (cut at 24 characters) and at most one property such as Field.Area. Never a person unless a person property is named; private properties and e-mail addresses are never printed.' } as const;

export const FIELD_EXPORT_OPS: AnyOp[] = [
  {
    id: 'issues.select', label: 'Issues: select issues', group: 'Issues', version: 1, effect: 'view', needs: ['model'], undo: 'none',
    surfaces: ['palette', 'cli', 'mcp', 'script'], ledger: 'never', replay: 'note',
    description: 'Select issues in the Issues list (the multi-selection): by number, within a radius of an issue on the same level, by a query, or all shown. The selection is what "Export for the field" starts from. mode: replace (default), add, remove or toggle. On the command line there is no list, so the matches are only reported.',
    params: {
      type: 'object',
      properties: {
        ids: IDS,
        near: { type: 'string', maxLength: 200, description: 'An issue (#12, an id, a guid), an element tag or a point "x,y,z": select the issues within radius metres in plan.' },
        radius: { type: 'number', minimum: 0, description: 'Metres, with near.' },
        sameLevel: { type: 'boolean', default: false, description: 'With near: only the issues on the level of the reference.' },
        where: { type: 'string', maxLength: 1000, description: 'Select the issues that pass this query, such as Status = \'Open\' AND Priority = \'High\'.' },
        all: { type: 'boolean', default: false, description: 'Select every issue the list shows.' },
        clear: { type: 'boolean', default: false, description: 'Clear the selection.' },
        mode: { type: 'string', enum: ['replace', 'add', 'remove', 'toggle'], default: 'replace', description: 'How the matches change the selection.' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { count: { type: 'integer' }, selected: { type: 'integer' }, numbers: { type: 'array' }, text: { type: 'string' }, mode: { type: 'string' } } },
    load: () => import('./fieldExportOpImpl').then((m) => m.issuesSelect),
  },
  {
    id: 'issues.selection', label: 'Issues: read the selection', group: 'Issues', version: 1, effect: 'read', needs: ['model'], undo: 'none',
    surfaces: ['palette', 'cli', 'mcp', 'script'], ledger: 'never', replay: 'note',
    description: 'The issues selected in the Issues list: number, title, status and level of each.',
    params: { type: 'object', properties: {}, additionalProperties: false },
    result: { type: 'object', properties: { count: { type: 'integer' }, issues: { type: 'array' } } },
    load: () => import('./fieldExportOpImpl').then((m) => m.issuesSelection),
  },
  {
    id: 'issues.report', label: 'Issues: PDF sheets', group: 'Issues', version: 1, effect: 'export', needs: ['model', 'viewer'], undo: 'none',
    surfaces: ['palette', 'mcp', 'script'], ledger: 'never', replay: 'note',
    description: 'The PDF report of issues: a summary page (counts and the table) and one sheet per issue with the 3D view, the plan, the photos, a small plan of the pins around it and its fields. ids chooses the issues (the list as shown when absent); summary false leaves out the cover.',
    params: {
      type: 'object',
      properties: {
        ids: IDS,
        summary: { type: 'boolean', default: true, description: 'A summary page first.' },
        page: { type: 'string', enum: ['A4', 'Letter'], default: 'A4', description: 'Page size.' },
        photos: { type: 'boolean', default: true, description: 'The photos of each issue.' },
        sitePlan: { type: 'boolean', default: false, description: 'A small plan of the pins around each issue.' },
        modelViews: { type: 'boolean', default: true, description: 'An issue with no stored snapshot gets a 3D picture of the model, drawn by the viewer: its saved view, else its element, else its pin.' },
        planSection: { type: 'boolean', default: false, description: 'A plan and a section of the model at each issue (slower).' },
        title: { type: 'string', maxLength: 200, description: 'The title of the cover.' },
        fileName: { type: 'string', maxLength: 120, description: 'The file name without .pdf (default xray-issues, the model and the time).' },
        captions: CAPTIONS,
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { file: { type: 'string' }, issues: { type: 'integer' }, pages: { type: 'integer' }, bytes: { type: 'integer' }, images: { type: 'object' } } },
    load: () => import('./fieldExportOpImpl').then((m) => m.issuesReport),
  },
  {
    id: 'issues.exportField', label: 'Issues: export for the field', group: 'Issues', version: 1, effect: 'export', needs: ['model'], undo: 'none',
    surfaces: ['palette', 'cli', 'mcp', 'script'], ledger: 'never', replay: 'note',
    description: 'One step to what a person on site needs: an interactive HTML page (plan and 3D pictures drawn by the viewer, GPS "You are here", compass, heading-up, Nearby, photos) and/or PDF sheets, for the selected issues, the ones the list shows, the open ones, or those near an issue. It runs issues.overhead, issues.overheadBatch and issues.report underneath. In a script: export field "Level 2 walk" as html with gps, compass, nearby, 3d.',
    params: {
      type: 'object',
      properties: {
        name: { type: 'string', maxLength: 200, description: 'The title of the pages and the start of the file names.' },
        which: { type: 'string', enum: ['selection', 'filter', 'open', 'all'], description: 'Which issues: the selection (default when there is one), what the list shows, the open ones, or all. ids, near and where replace it.' },
        ids: IDS,
        near: { type: 'string', maxLength: 200, description: 'Issues within radius metres of this (an issue such as #12, or a point).' },
        radius: { type: 'number', minimum: 0, description: 'Metres, with near (default 10).' },
        sameLevel: { type: 'boolean', default: false, description: 'With near: only the level of the reference.' },
        where: { type: 'string', maxLength: 1000, description: 'A query on the issues.' },
        format: { type: 'string', enum: ['html', 'pdf', 'both'], default: 'html', description: 'html: one offline page. pdf: sheets. both: one zip with the two.' },
        panes: { type: 'string', enum: ['both', 'plan', '3d'], default: 'both', description: 'html: the panes the page starts with.' },
        panel: { type: 'string', enum: ['open', 'closed', 'none'], default: 'closed', description: 'html: the properties panel.' },
        gps: { type: 'boolean', default: true, description: 'html: the live map (needs a model with a location; the page has none without).' },
        compass: { type: 'boolean', default: true, description: 'html: the compass rose and button.' },
        marks: { type: 'boolean', default: true, description: 'html: people on site can mark issues, add a note or a photo and send the file back (needs gps).' },
        headingUp: { type: 'boolean', default: false, description: 'html: start with the map turned the way the device faces.' },
        nearbyMode: { type: 'boolean', default: true, description: 'html: the Nearby row.' },
        nearby: { type: 'number', minimum: 5, maximum: 500, default: 25, description: 'html: the radius Nearby starts with.' },
        photos: { type: 'boolean', default: false, description: 'html: embed the photos.' },
        progress: { type: 'boolean', default: false, description: 'html: site progress capture (needs a 4D plan).' },
        pictures: { type: 'string', enum: ['none', 'area', 'issues', 'both'], default: 'both', description: 'html: the 3D pictures the viewer draws into the page. area: one 3D overview of the region. issues: a picture per issue, shown when its pin is clicked and in the properties panel (the first 60 of a page). both: the two. none: a page with the plan only.' },
        look: { type: 'string', enum: ['cutaway', 'current', 'solid', 'ghost', 'xray', 'glow'], default: 'cutaway', description: 'html: how the plan and the 3D pictures are drawn. cutaway: only what starts below a cut just above the highest issue, so roofs and upper decks do not hide the rooms. current: as the viewer shows it.' },
        model3d: { type: 'string', enum: ['none', 'near'], default: 'none', description: 'html: none (default) or near. near packs the parts within model3dRadius metres of each issue into the page as an interactive 3D model. It needs the live page (gps) and adds about 1 MB.' },
        model3dRadius: { type: 'number', minimum: 1, maximum: 30, default: 5, description: 'html with model3d near: the metres round each issue, 1 to 30 (default 5).' },
        summary: { type: 'boolean', default: true, description: 'pdf: a summary page first.' },
        page: { type: 'string', enum: ['A4', 'Letter'], default: 'A4', description: 'pdf: page size.' },
        pdfPhotos: { type: 'boolean', default: true, description: 'pdf: the photos.' },
        sitePlan: { type: 'boolean', default: true, description: 'pdf: a small plan of the pins around each issue.' },
        modelViews: { type: 'boolean', default: true, description: 'pdf: a 3D picture of the model for an issue that has no stored snapshot.' },
        captions: CAPTIONS,
        perLevel: { type: 'boolean', default: false, description: 'html: one page per level, in one zip with an index.' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { file: { type: 'string' }, files: { type: 'array' }, issues: { type: 'integer' }, pinned: { type: 'integer' }, pages: { type: 'integer' }, notes: { type: 'array' } } },
    load: () => import('./fieldExportOpImpl').then((m) => m.issuesExportField),
  },
];
