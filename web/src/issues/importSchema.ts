// The published format of the issue import, `xray-issue-import/1`: one table of fields from which the JSON Schema, the CSV template and the
// reference text are made. Pure: no DOM. `public/schemas/xray-issue-import-1.schema.json` and the field table of
// docs-features/issue-import.md are generated from here (`UPDATE_ISSUE_IMPORT=1 npx vitest run tests/issue-import-schema.test.ts`);
// the drift test keeps schema, parser keys (importMap CANONICAL and SYNONYMS) and docs together.

import { CANONICAL, PERSON_SYNONYMS, SYNONYMS } from './importMap';
import { IMPORT_LIMITS } from './importLimits';

export const ISSUE_IMPORT_FORMAT = 'xray-issue-import/1';
export const ISSUE_IMPORT_SCHEMA_ID = 'https://xray-viewer.example/schemas/xray-issue-import-1.schema.json';
export const ISSUE_IMPORT_SCHEMA_FILE = 'xray-issue-import-1.schema.json';

export interface ImportFieldDoc {
  /** JSON key and CSV column header. */
  key: string;
  /** Human type. */
  type: string;
  /** The JSON Schema of the value. */
  schema: Record<string, unknown>;
  summary: string;
  /** Header words accepted for it in a CSV or an undeclared JSON (importMap). */
  synonyms: readonly string[];
}

const syn = (target: keyof typeof SYNONYMS): readonly string[] => SYNONYMS[target];
const str = { type: 'string' };
const num = { type: 'number' };

/** The fields of an issue, in the order of the table. Every key is in importMap CANONICAL (the drift test checks it). */
export const ISSUE_FIELDS: readonly ImportFieldDoc[] = [
  { key: 'externalId', type: 'text or integer', schema: { type: ['string', 'integer'], minLength: 1 }, summary: 'Your own id of the issue. With the source name it is the dedupe key: a second import updates the issue instead of adding one. Without it every import adds the issue again.', synonyms: syn('externalId') },
  { key: 'title', type: 'text', schema: { ...str, minLength: 1 }, summary: 'The title (cut at 200 characters). Required in JSON; without one the issue is titled from its type and id.', synonyms: syn('title') },
  { key: 'type', type: 'text', schema: str, summary: 'RFI, Punch, Inspection, Work order or any type of your project. Empty: the default type of the import (Punch).', synonyms: syn('type') },
  { key: 'status', type: 'text', schema: str, summary: 'Open, In progress, Closed or a status of your project. Empty: Open. An issue that exists already keeps its status unless "Update status from file" is ticked.', synonyms: syn('status') },
  { key: 'priority', type: 'text', schema: str, summary: 'For example Low, Medium, High.', synonyms: syn('priority') },
  { key: 'description', type: 'text', schema: str, summary: 'Longer text (cut at 2,000 characters).', synonyms: syn('description') },
  { key: 'due', type: 'date', schema: { ...str, pattern: '^\\d{4}-\\d{2}-\\d{2}([T ].*)?$' }, summary: 'Due date, ISO 8601: 2027-01-15 or 2027-01-15T08:00:00Z. A CSV also takes 15.01.2027 (day first with dots) and 1/15/2027 (month first with slashes).', synonyms: syn('dueDate') },
  { key: 'level', type: 'text', schema: str, summary: 'Storey name or number: Level 02, LVL2, L2, 2 all mean the same. Empty: taken from the element, else from z.', synonyms: syn('level') },
  { key: 'tag', type: 'text', schema: str, summary: 'The tag of the element (P-101A, a KKS code, a line number). Found in the model through the property you confirm in the dialog.', synonyms: syn('tag') },
  { key: 'globalId', type: 'IFC GlobalId', schema: { ...str, pattern: '^[0-9A-Za-z_$]{22}$' }, summary: 'The 22 character IFC GlobalId of the element. The strongest anchor.', synonyms: syn('globalId') },
  { key: 'x', type: 'number', schema: num, summary: 'Easting of the pin in the unit and frame of the document (or of the dialog).', synonyms: syn('x') },
  { key: 'y', type: 'number', schema: num, summary: 'Northing of the pin.', synonyms: syn('y') },
  { key: 'z', type: 'number', schema: num, summary: 'Height of the pin. Without z the level, then the elevation, then the middle of the model gives it.', synonyms: syn('z') },
  { key: 'lat', type: 'number', schema: { ...num, minimum: -90, maximum: 90 }, summary: 'Latitude in degrees (WGS 84). Needs a georeferenced model and lon.', synonyms: syn('lat') },
  { key: 'lon', type: 'number', schema: { ...num, minimum: -180, maximum: 180 }, summary: 'Longitude in degrees (WGS 84).', synonyms: syn('lon') },
  { key: 'elevation', type: 'number', schema: num, summary: 'Height for a row that has x and y or lat and lon but no z, in the unit of the document.', synonyms: syn('elevation') },
  { key: 'assignee', type: 'text', schema: str, summary: 'A person. Dropped on import unless "Keep people\'s names" is ticked; never written to the log.', synonyms: PERSON_SYNONYMS },
  { key: 'labels', type: 'list of text', schema: { type: ['array', 'string'], items: str }, summary: 'Labels. In JSON a list, or one text with ; , or | between the labels. In CSV one cell with ; , or | between them.', synonyms: syn('labels') },
  { key: 'props', type: 'object', schema: { type: 'object', additionalProperties: { type: 'object', additionalProperties: { type: ['string', 'number', 'boolean'] } } }, summary: 'Properties in sets: { "Field": { "Specialty": "Mechanical", "Cost": 120.5 } }. In CSV one column per property named Set.Prop. Values are text unless the set\'s template says number, yes/no or date.', synonyms: [] },
];

export const CSV_TEMPLATE_COLUMNS = ['externalId', 'title', 'type', 'status', 'priority', 'description', 'due', 'level', 'tag', 'globalId', 'x', 'y', 'z', 'lat', 'lon', 'elevation', 'assignee', 'labels', 'Field.Specialty'] as const;
const CSV_TEMPLATE_ROW = ['PP-001', 'Pump coupling guard missing', 'Punch', 'Open', 'High', 'Fit the guard before the first run.', '2027-01-15', 'Grade +0.0', 'P-101A', '', '', '', '', '', '', '', 'Mechanical contractor', 'pump;guard', 'Mechanical'];

const csvCell = (s: string): string => (/[",\n;]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);
export const csvTemplate = (): string => `${CSV_TEMPLATE_COLUMNS.join(',')}\n${CSV_TEMPLATE_ROW.map(csvCell).join(',')}\n`;

const EXAMPLE_ISSUES = [
  { externalId: 'PP-001', title: 'Pump P-101A coupling guard missing', type: 'Punch', status: 'Open', priority: 'High', due: '2027-01-15', level: 'Grade +0.0', tag: 'P-101A', labels: ['pump'], props: { Field: { Specialty: 'Mechanical' } } },
  { externalId: 'PP-052', title: 'Oil stain on the grade slab', type: 'Punch', status: 'Open', x: 12.4, y: 3.1, z: 0 },
];

/** The JSON Schema (draft 2020-12) of format `xray-issue-import/1`. Deterministic. */
export function buildSchema(): Record<string, unknown> {
  const issueProps: Record<string, unknown> = {};
  for (const f of ISSUE_FIELDS) issueProps[f.key] = { ...f.schema, description: f.summary };
  const example = {
    $schema: ISSUE_IMPORT_SCHEMA_ID,
    format: ISSUE_IMPORT_FORMAT,
    source: { name: 'process-plant-punch', system: 'Site punch tool', exported: '2026-12-01' },
    frame: 'ifc',
    units: 'm',
    issues: EXAMPLE_ISSUES,
  };
  return {
    $schema: 'https://json-schema.org/draft/2020-12/schema',
    $id: ISSUE_IMPORT_SCHEMA_ID,
    title: 'X-ray issue import, version 1',
    description: `A list of issues (punch, RFI, inspection, work order) for the Import issues dialog and the issues.import operator. The document form is an object with "format": "${ISSUE_IMPORT_FORMAT}"; a bare array of issues is read too and is not validated. At most ${IMPORT_LIMITS.maxRows.toLocaleString('en-US')} issues and ${IMPORT_LIMITS.maxBytes / 1024 / 1024} MB. An issue with a key this schema does not name keeps its value as a property of the set "Field".`,
    oneOf: [{ $ref: '#/$defs/document' }, { $ref: '#/$defs/issues' }],
    examples: [example],
    $defs: {
      document: {
        type: 'object',
        required: ['format', 'issues'],
        properties: {
          $schema: { type: 'string', description: 'The id of this schema; informative.' },
          format: { const: ISSUE_IMPORT_FORMAT, description: 'Declares the format. A document with this key is checked against this schema before it is imported.' },
          source: {
            type: 'object',
            required: ['name'],
            properties: {
              name: { type: 'string', minLength: 1, description: 'Names the list for the dedupe rule (source + externalId). Default: the file name without date or version.' },
              system: { type: 'string', description: 'The system that wrote the file; informative.' },
              exported: { type: 'string', description: 'When the file was written, ISO 8601; informative.' },
            },
            additionalProperties: true,
            description: 'Where the list comes from.',
          },
          frame: { enum: ['ifc', 'viewer'], description: 'Frame of x, y, z: IFC project coordinates (default) or the viewer frame. The dialog starts with this value.' },
          units: { enum: ['m', 'mm', 'ft'], description: 'Unit of x, y, z and elevation (default m). The dialog starts with this value.' },
          issues: { $ref: '#/$defs/issues' },
        },
        additionalProperties: true,
      },
      issues: { type: 'array', maxItems: IMPORT_LIMITS.maxRows, items: { $ref: '#/$defs/issue' }, description: 'The issues.' },
      issue: {
        type: 'object',
        required: ['title'],
        properties: issueProps,
        additionalProperties: true,
      },
    },
  };
}

/** The reference text (`issues.importSchema` format markdown). The field table is also pasted into docs-features/issue-import.md. */
export function fieldTable(): string {
  const rows = ISSUE_FIELDS.map((f) => `| \`${f.key}\` | ${f.type} | ${f.summary} | ${f.synonyms.length ? f.synonyms.map((s) => `\`${s}\``).join(' ') : 'none; use \`Set.Prop\`'} |`);
  return ['| Field | Type | Meaning | Other header words accepted |', '| --- | --- | --- | --- |', ...rows].join('\n');
}

export function referenceMarkdown(): string {
  return [
    `# Issue import format ${ISSUE_IMPORT_FORMAT}`,
    '',
    `A list of issues as JSON (an object with \`"format": "${ISSUE_IMPORT_FORMAT}"\`, or a bare array of issues) or as CSV (header in row 1, \`,\` or \`;\`, UTF-8). Up to ${IMPORT_LIMITS.maxRows.toLocaleString('en-US')} rows and ${IMPORT_LIMITS.maxBytes / 1024 / 1024} MB.`,
    '',
    fieldTable(),
    '',
    'Document keys: `format` (required), `source` { name, system, exported }, `frame` (ifc or viewer), `units` (m, mm or ft), `issues` (required).',
    'Placing: GlobalId, then tag (through the confirmed element property), then x, y, z, then lat and lon, else the issue stays unplaced.',
    'Dedupe: source name + externalId, trimmed and case-folded; the first row of a file wins.',
    '',
    'Schema: `issues.importSchema` with format json-schema. Guide: docs-features/issue-import.md.',
    '',
  ].join('\n');
}

export type ImportSchemaFormat = 'json-schema' | 'csv-template' | 'markdown';
export const IMPORT_SCHEMA_FORMATS: readonly ImportSchemaFormat[] = ['json-schema', 'csv-template', 'markdown'];

export function importSchemaText(format: ImportSchemaFormat): { text: string; name: string; mime: string } {
  if (format === 'csv-template') return { text: csvTemplate(), name: 'xray-issue-import-template.csv', mime: 'text/csv;charset=utf-8' };
  if (format === 'markdown') return { text: referenceMarkdown(), name: 'xray-issue-import-1.md', mime: 'text/markdown;charset=utf-8' };
  return { text: `${JSON.stringify(buildSchema(), null, 2)}\n`, name: ISSUE_IMPORT_SCHEMA_FILE, mime: 'application/schema+json' };
}

/** Keys of CANONICAL that are not fields (a drift guard for the test): none. */
export const canonicalOnly = (): string[] => Object.keys(CANONICAL).filter((k) => !ISSUE_FIELDS.some((f) => f.key === k));
