// Manifest of the issue import operator (docs/design/operators.md section 7). Data only: the implementation is in `opsImpl.ts`.

import type { AnyOp } from '../ops/types';
import { PIN_OPS } from './pinOps';

export const ISSUE_OPS: AnyOp[] = [
  {
    id: 'issues.import', label: 'Issues: import a CSV or JSON list', group: 'BCF', version: 1, effect: 'write', needs: ['model'], undo: 'none',
    surfaces: ['palette', 'cli'], ledger: 'domain', replay: 'note',
    description: 'Import a punch or RFI list, anchored by tag or coordinates, with the location from the partitions. On the command line it writes the issues as BCF under --out; the console summary goes to standard error.',
    params: {
      type: 'object',
      properties: {
        file: { type: 'object', format: 'file', description: 'The list, .csv or .json. In the viewer the file picker opens when it is absent.' },
        source: { type: 'string', maxLength: 120, description: 'Names the list for dedupe; the file name without date or version when absent.' },
        tagProp: { type: 'string', maxLength: 400, default: 'auto', description: 'The element property that holds the tags: "auto" (only when one property is clearly the tag property), "none", or a property key; several separated by comma.' },
        mapping: { type: 'object', description: 'Column name to target: title, description, type, status, priority, dueDate, labels, level, tag, globalId, x, y, z, externalId, ignore, or Set.Prop. Detected when absent.' },
        unit: { type: 'string', enum: ['m', 'mm', 'ft'], default: 'm', description: 'Unit of x, y, z.' },
        frame: { type: 'string', enum: ['ifc', 'viewer'], default: 'ifc', description: 'Frame of x, y, z.' },
        defaultType: { type: 'string', maxLength: 80, default: 'Punch', description: 'Topic type of rows without one.' },
        updateStatus: { type: 'boolean', default: false, description: 'Let the file overwrite the status of an issue that exists already.' },
        dryRun: { type: 'boolean', default: false, description: 'Plan only: report the counts and change nothing.' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { counts: { type: 'object' }, tagProperties: { type: 'array' } } },
    load: () => import('./opsImpl').then((m) => m.issuesImport),
  },
  {
    id: 'issues.loadSample', label: 'Issues: load the sample issues of this model', group: 'BCF', version: 1, effect: 'write', needs: ['model', 'viewer'], undo: 'none',
    surfaces: ['palette', 'mcp'], ledger: 'domain', replay: 'note',
    description: 'Add the sample issue set that ships for the open sample model (the process plant or the FZK-Haus) as issues with pins, so a script or a walkthrough has something to visit. Importing it again updates the same issues. A model without a sample set answers with an error.',
    params: {
      type: 'object',
      properties: {
        name: { type: 'string', maxLength: 80, description: 'The id of a sample list (process-plant-punch, process-plant-punch-json, fzk-haus-punch). The set of the open model when absent.' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { list: { type: 'string' }, counts: { type: 'object' } } },
    load: () => import('./opsImpl').then((m) => m.issuesLoadSample),
  },
  {
    id: 'issues.importSchema', label: 'Issues: import format and schema', group: 'BCF', version: 1, effect: 'read', needs: [], undo: 'none',
    surfaces: ['palette', 'cli', 'mcp'], ledger: 'never', replay: 'note',
    description: 'The published format of the issue import, xray-issue-import/1: the JSON Schema (json-schema), a CSV template with the canonical columns (csv-template) or the field reference (markdown). The text is in the result and, with write on, also written: on the command line to --out, in the viewer as a download.',
    params: {
      type: 'object',
      properties: {
        format: { type: 'string', enum: ['json-schema', 'csv-template', 'markdown'], default: 'json-schema', description: 'Which text.' },
        write: { type: 'boolean', default: true, description: 'Write the text as a file (--out on the command line). Off: only the result holds it.' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { format: { type: 'string' }, name: { type: 'string' }, text: { type: 'string' }, bytes: { type: 'integer' } } },
    load: () => import('./importSchemaOp').then((m) => m.issuesImportSchema),
  },
  {
    id: 'issues.createOn', label: 'Issues: create on elements', group: 'Issues', version: 1, effect: 'write', needs: ['model'], undo: 'none',
    surfaces: ['palette', 'cli', 'mcp'], ledger: 'run', replay: 'note',
    description: 'Create one issue on each element given by GlobalId, anchored at the element (pin at its centre, level and location from the element). The title is a template: {type}: {tag} when absent. On the command line it adds the issues to --issues (or starts a new list) and writes the BCF under --out. In the viewer the selection is taken when the palette asks.',
    poll: (ctx) => (ctx.viewer && !ctx.services.has('field') ? 'The field issues are not installed.' : null),
    params: {
      type: 'object',
      properties: {
        globalIds: { type: 'array', items: { type: 'string', format: 'globalId' }, maxItems: 2000, description: 'The elements, by GlobalId (up to 2000). On the command line a comma separated list.' },
        type: { type: 'string', maxLength: 80, description: 'The issue type: RFI, Punch, Inspection, Work order or a type of the project.' },
        title: { type: 'string', maxLength: 200, 'x-private': true, description: 'Title, or a template with {type}, {tag}, {name}, {class}, {level}. Default {type}: {tag}.' },
      },
      required: ['globalIds', 'type'],
      additionalProperties: false,
    },
    result: { type: 'object', properties: { created: { type: 'integer' }, guids: { type: 'array' }, missing: { type: 'integer' } } },
    load: () => import('./createOnImpl').then((m) => m.issuesCreateOn),
  },
  {
    id: 'issues.related', label: 'Issues: find related to', group: 'Issues', version: 1, effect: 'read', needs: ['model', 'issues'], undo: 'none',
    surfaces: ['palette', 'cli', 'mcp', 'script'], ledger: 'never', replay: 'note',
    description: 'The issues of a type that stand in a relation to a reference issue or element: on the same level, unit, part, cell, zone or system, with the same value of a property (Set.Prop), or within N metres (3D, or in plan). The reference is an external id (ABC-123), a pin number (#12), a BCF index, a guid, a title, or an element tag, name or GlobalId. On the command line the issues come from --issues FILE.bcfzip (alias --bcf) and a table with the distance goes to standard error.',
    params: {
      type: 'object',
      properties: {
        ref: { type: 'string', maxLength: 200, description: 'The reference: ABC-123, #12, a title, or an element tag, name or GlobalId. Two matches is an error that lists them.' },
        relation: { type: 'string', maxLength: 120, description: 'level, unit, part, cell, zone, system, distance, planDistance, or a property such as Field.Area.' },
        within: { type: 'number', minimum: 0, description: 'Metres, for distance and planDistance.' },
        types: { type: 'array', items: { type: 'string', maxLength: 80 }, maxItems: 20, description: 'Topic types to keep, such as Inspection. All types when absent.' },
      },
      required: ['ref', 'relation'],
      additionalProperties: false,
    },
    result: { type: 'object', properties: { query: { type: 'string' }, reference: { type: 'object' }, count: { type: 'integer' }, issues: { type: 'array' } } },
    load: () => import('./relatedOpImpl').then((m) => m.issuesRelated),
  },
  {
    id: 'issues.overhead', label: 'Issues: export overhead view (SVG or HTML)', group: 'Issues', version: 1, effect: 'export', needs: ['model'], undo: 'none',
    surfaces: ['palette', 'cli', 'mcp', 'script'], ledger: 'never', replay: 'note',
    description: 'The model seen from above, north up: each element as its outline (the convex hull of its vertices, at most 24 points) in its own colour, lighter the higher its top, painted from low to high, with the numbered pins of the issues in a region coloured by type (in the viewer, by the active colour rule), a legend, scale bar and north arrow. Writes a standalone SVG, or one HTML file with the SVG and a sortable table of the issues (hover a row to mark its pin, click a pin to jump to its row); with gps (html, georeferenced models only) the HTML is a live map page that makes no network request: device position with walking direction and trail, a compass rose, Heading up, distance, bearing and a turn hint to an issue, pins that merge into count bubbles where they overlap, directions. The file name is <model>-issues-<region>.<svg|html>. No private properties and no names of people. A subset of the issues: where (the issue query language: Type, Status, Priority, Level, unit, Field.Area...), near with radius (metres in plan, optionally on the level of the reference), region bbox:x0,y0,x1,y1; splitBy writes one file per level, unit, type, priority, status or property value, plus an index.html with the counts (in the viewer one zip). On the command line the issues come from --issues FILE.bcfzip, or a CSV or JSON list that is imported on the fly (--issues list.json), and the outlines from the vertices of the model; there is no filter state, so every issue is used. In a script: export issues.overhead(format = "html", where = "Priority = \'High\'") (a downloaded file only: nothing stored changes).',
    params: {
      type: 'object',
      properties: {
        region: { type: 'string', maxLength: 200, default: 'model', description: 'model, level:<storey name>, cell:<scheme>/<key> (a partition cell, such as cell:tagPrefix/20), bbox:x0,y0,x1,y1 (a rectangle of the plan in IFC metres, such as bbox:0,0,40,25), or box (the section box, in the viewer).' },
        where: { type: 'string', maxLength: 1000, description: 'Keep the issues that pass this query, on top of the region: Type = \'RFI\', Status = \'Open\' AND Priority IN (\'High\', \'Critical\'), Level = \'Deck\', unit = \'20\', Field.Area = \'North\'. The columns are those of the issues table; xray ops show issues.related lists the relations.' },
        near: { type: 'string', maxLength: 200, description: 'Keep the issues within radius metres (in plan) of this: an issue (#12, ABC-123, a title, a guid), an element (tag, name or GlobalId) or a point "x,y,z" or "x,y" (IFC metres). The plan shows the square around it.' },
        radius: { type: 'number', minimum: 0, description: 'Metres, with near.' },
        sameLevel: { type: 'boolean', default: false, description: 'With near: only the issues on the level of the reference.' },
        splitBy: { type: 'string', maxLength: 120, description: 'One file per value of level, unit, part, cell, type, priority, status or a property such as Field.Area, named <model>-<value>-<look>.<ext>, and an index.html with the counts. On the command line --out is then a directory; in the viewer the files come as one zip.' },
        title: { type: 'string', maxLength: 200, description: 'The title of the page and the title block. {group} and {model} are replaced.' },
        fileName: { type: 'string', maxLength: 200, description: 'A template for the file name without folders: {model} {region} {group} {look} {job} {n}, such as {model}-{group}-open. The extension is added.' },
        filter: { type: 'boolean', default: true, description: 'Apply the current filter and pin rules of the Issues panel (viewer). False: every issue in the region.' },
        format: { type: 'string', enum: ['svg', 'html'], default: 'svg', description: 'svg: the plan alone with its title block. html: the SVG and a sortable table in one file that works offline.' },
        props: { type: 'array', items: { type: 'string', maxLength: 120 }, maxItems: 12, description: 'Issue properties for the table of the HTML, such as Field.Specialty. Private properties are left out.' },
        gps: { type: 'boolean', default: false, description: 'html only, needs a model with a location (IfcMapConversion in a UTM system, IfcSite latitude and longitude, or in the viewer a map location set by hand): the page embeds the transform and each issue\'s latitude and longitude and gets You are here (the device position drawn on the plan with its accuracy, the direction you are walking and a short trail), a compass rose and Heading up, distance, bearing and a turn hint to a selected issue, Next nearest open issue, count bubbles for overlapping pins, a Directions link per issue, and a calibration (I\'m at this pin). The page makes no network request; the position, course and trail stay in the page.' },
        look: { type: 'string', enum: ['current', 'solid', 'ghost', 'xray', 'glow', 'cutaway'], default: 'current', description: 'How the plan is drawn, after the display modes of the viewer: solid (the plan as it is), ghost (pale translucent fills with thin outlines, the elements the issues are anchored to solid), xray (dark ground, outlines only that build up where elements overlap, anchored elements brighter), glow (dark ground, everything dim, anchored elements and pins glow), cutaway (only elements that start below a cut height, so roofs and upper decks do not hide the grade). current: the display mode of the viewer, solid without one.' },
        cut: { type: 'number', description: 'look cutaway: the cut elevation in metres (IFC z). Default: the highest issue plus 1.5 m.' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { file: { type: 'string' }, region: { type: 'string' }, issues: { type: 'integer' }, bytes: { type: 'integer' }, look: { type: 'string' }, count: { type: 'integer' }, files: { type: 'array' } } },
    load: () => import('./overheadOpImpl').then((m) => m.issuesOverhead),
  },
  {
    id: 'issues.overheadBatch', label: 'Issues: export many overhead views (a job list)', group: 'Issues', version: 1, effect: 'export', needs: ['model'], undo: 'none',
    surfaces: ['palette', 'cli', 'mcp'], ledger: 'never', replay: 'note',
    description: 'Many overhead views in one run: the model and the issues are read once and each job writes its files, then an index.html lists them with their counts (in the viewer one zip). A job is { name, where, region, near, radius, sameLevel, splitBy, look, format, gps, props, title, fileName, cut } with the meaning of issues.overhead; the list is jobs, or a JSON file (jobsFile) that is a list of jobs or { "defaults": {...}, "jobs": [...] }, where each job takes the defaults it does not set. On the command line: xray batch jobs.json --issues list.json --out dir/ model.ifc.',
    params: {
      type: 'object',
      properties: {
        jobs: { type: 'array', items: { type: 'object' }, maxItems: 200, description: 'The jobs, as data.' },
        jobsFile: { type: 'object', format: 'file', description: 'A JSON file with the jobs. In the viewer the file picker opens.' },
        filter: { type: 'boolean', default: true, description: 'Apply the current filter and pin rules of the Issues panel (viewer). False: every issue.' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { file: { type: 'string' }, index: { type: 'string' }, count: { type: 'integer' }, issues: { type: 'integer' }, bytes: { type: 'integer' }, files: { type: 'array' } } },
    load: () => import('./overheadOpImpl').then((m) => m.issuesOverheadBatch),
  },
  ...PIN_OPS,
] as AnyOp[];
